#!/usr/bin/env python3
"""PreToolUse guard for the data-rca skill.

Asks the user to confirm when a tool call looks like it changes data, runs a job
or posts something. It is a safety net, not a security boundary: it cannot see
writes hidden inside stored functions, scripts or dynamically built SQL. Use a
read-only database account.
"""
import bisect
import json
import os
import re
import shlex
import sys

# ---------------------------------------------------------------- SQL

PART = r"(?:\"[^\"\n]+\"|`[^`\n]+`|\[[^\]\n]+\]|[\w$#@{}:-]+)"
NAME = rf"{PART}(?:\.{PART})*"
OBJECT = (
    r"(?:TABLE|VIEW|INDEX|SCHEMA|DATABASE|COLUMN|FUNCTION|PROCEDURE|TRIGGER|SEQUENCE|TYPE|ROLE|USER|"
    r"STAGE|STREAM|TASK|PIPE|WAREHOUSE|POLICY|PARTITION|CONSTRAINT|CATALOG|MODEL|EXTENSION|KEYSPACE)"
)
MODIFIER = (
    r"(?:(?:TEMP|TEMPORARY|TRANSIENT|EXTERNAL|MATERIALIZED|UNIQUE|GLOBAL|LOCAL|UNLOGGED|VIRTUAL|SECURE|"
    r"DYNAMIC|CLUSTERED|NONCLUSTERED|FOREIGN|RECURSIVE|SNAPSHOT|ICEBERG|HYBRID)\s+){0,4}"
)
START = r"(?:^|[;\"'(])[ \t]*"
END = r"\s*(?:\Z|[;\"')])"

SQL_WRITES = [
    ("INSERT", rf"\bINSERT\s+(?:INTO|OVERWRITE|IGNORE|OR\s+\w+\s+INTO)\b"
               rf"|\bINSERT\s+{NAME}\s*(?:\(|VALUES\b|SELECT\b|DEFAULT\b)"),
    ("DELETE", rf"\bDELETE\s+FROM\b|\bDELETE\s+{NAME}\s+(?:WHERE|FROM)\b|{START}DELETE\s+{NAME}{END}"),
    ("MERGE", rf"\bMERGE\s+INTO\b|\bMERGE\s+{NAME}\s[^;]{{0,300}}?\bUSING\b"),
    ("TRUNCATE", rf"\bTRUNCATE\s+TABLE\b|{START}TRUNCATE\s+{NAME}\s*(?:\Z|[;,\"']|CASCADE\b|RESTART\b)"),
    ("DROP", rf"\b(?:DROP|UNDROP)\s+{MODIFIER}{OBJECT}\b"),
    ("ALTER", rf"\bALTER\s+{MODIFIER}{OBJECT}\b|\bRENAME\s+TABLE\b"),
    ("CREATE", rf"\bCREATE\s+(?:OR\s+(?:REPLACE|ALTER)\s+)?{MODIFIER}{OBJECT}\b"),
    ("REPLACE", r"\bREPLACE\s+INTO\b"),
    ("SELECT INTO", r"\bINTO\s+(?:OUTFILE|DUMPFILE)\b"),
    ("GRANT or REVOKE", r"\b(?:GRANT|REVOKE)\s+(?:ALL|SELECT|INSERT|UPDATE|DELETE|USAGE|ROLE|OWNERSHIP|"
                        r"EXECUTE|CREATE|MODIFY|TRUNCATE|REFERENCES)\b[^;]{0,300}?\b(?:ON|TO|FROM)\b"),
    ("bulk load or export", rf"\bCOPY\s+INTO\b|\bCOPY\s+{NAME}\s*(?:\([^)]{{0,600}}\)\s*)?(?:FROM|TO)\b"
                            r"|\bLOAD\s+DATA\b|\bEXPORT\s+DATA\b|\bUNLOAD\s*\("),
    ("file removal or upload", r"\b(?:REMOVE|RM)\s+@\S|\bPUT\s+'?file:"),
    ("table maintenance", rf"{START}VACUUM(?:\s+(?:FULL|FREEZE|VERBOSE|ANALYZE|REINDEX|RECLUSTER|DELETE\s+ONLY|SORT\s+ONLY)){{0,4}}"
                          rf"(?:\s*\([^)]{{0,200}}\))?(?:\s+{NAME})?(?:{END}|\s+(?:RETAIN|DRY|TO|INTO)\b)"
                          rf"|{START}OPTIMIZE\s+(?:TABLE\s+)?{NAME}(?:{END}|\s+(?:WHERE|ZORDER|FINAL|PARTITION|FULL|REWRITE|DEDUPLICATE)\b)"
                          r"|\bREFRESH\s+(?:MATERIALIZED\s+VIEW|DYNAMIC\s+TABLE|STREAMING\s+TABLE)\b"
                          rf"|\bMSCK\s+(?:REPAIR\s+)?TABLE\b|{START}REINDEX\b"),
    ("stored procedure or dynamic SQL", rf"\bEXECUTE\s+IMMEDIATE\b|{START}CALL\s+{NAME}\s*\("
                                        rf"|{START}EXEC(?:UTE)?\s+{NAME}"),
]
SQL_WRITES = [(label, re.compile(rx, re.I | re.M)) for label, rx in SQL_WRITES]

# These two are matched backwards, from SET and INTO, which stays fast on long text.
INTO_TABLE = re.compile(rf"\bINTO\s+{NAME}\s+FROM\b", re.I)
SET_CLAUSE = re.compile(rf"\bSET\s+(?:{NAME}|\([^)]{{1,300}}\))\s*[-+*/|]?=", re.I)
UPDATE_TARGET = re.compile(rf"\bUPDATE\s+(?:ONLY\s+|LOW_PRIORITY\s+|IGNORE\s+|OR\s+\w+\s+|TOP\s*\(\d+\)\s*)?{NAME}"
                           rf"(?:(?:\s+(?:AS\s+)?\w+)?\s*\Z|\s[^;]*\bJOIN\b)", re.I)

# Text that a query searches for, such as query_text ILIKE '%insert into x%', is not a statement.
LITERAL = r"r?'[^';\n]{0,500}'"
SEARCHED_TEXT = re.compile(
    rf"(\b(?:I?LIKE|RLIKE|REGEXP|SIMILAR\s+TO)\s+(?:(?:ANY|ALL)\s*)?\(?\s*|[!<>]?~\*?\s*"
    rf"|\b(?:REGEXP_\w+|RLIKE|CONTAINS|STRPOS|POSITION|INSTR|CHARINDEX|LOCATE)\s*\([^;'\"()]{{0,200}}){LITERAL}", re.I)


def strip_comments(text):
    text = re.sub(r"--[^\n]*", " ", text)
    parts, position = [], 0
    while True:
        start = text.find("/*", position)
        end = text.find("*/", start + 2) if start >= 0 else -1
        if end < 0:
            return "".join(parts) + text[position:]
        parts.append(text[position:start] + " ")
        position = end + 2


def words_before(word, text, ends):
    """For each end position, the text from the nearest few uses of a word, within the same statement."""
    starts = [match.start() for match in re.finditer(rf"\b{word}\b", text, re.I)] if ends else []
    for end in ends:
        last = bisect.bisect_left(starts, end)
        for start in starts[max(0, last - 3):last]:
            if end - start <= 1200 and ";" not in text[start:end]:
                yield text[start:end]


def has_update(text):
    ends = [match.start() for match in SET_CLAUSE.finditer(text)]
    return any(UPDATE_TARGET.match(part) for part in words_before("UPDATE", text, ends))


def has_select_into(text):
    ends = [match.start() for match in INTO_TABLE.finditer(text)]
    return any(True for _ in words_before("SELECT", text, ends))


def find_sql_write(text):
    """Name the first statement that writes. Checks the text with and without comments.

    A comment marker inside a string can hide a real statement, and a comment
    can split a pair of keywords.
    """
    text = SEARCHED_TEXT.sub(r"\1''", text)
    text = re.sub(r"\bSHOW\s+CREATE\b", "SHOW", text, flags=re.I)  # reads metadata only
    plain = strip_comments(re.sub(r"\\[nrt]", " ", text))
    for candidate in (text, plain) if plain != text else (text,):
        for label, pattern in SQL_WRITES:
            if pattern.search(candidate):
                return label
        if has_update(candidate):
            return "UPDATE"
        if has_select_into(candidate):
            return "SELECT INTO"
    return None


# ---------------------------------------------------------------- Shell

SQL_CLIENTS = set(
    "psql mysql mariadb sqlite sqlite3 duckdb bq snowsql snow sqlcmd bcp clickhouse clickhouse-client trino presto "
    "beeline hive spark-sql sqlplus sqlcl usql pgcli mycli litecli cockroach dbsqlcli databricks invoke-sqlcmd".split())
INTERPRETERS = set("python node ruby perl php rscript pyspark spark-submit".split())
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "pwsh", "powershell", "eval"}
WRAPPERS = SHELLS | set(
    "sudo env time nohup nice timeout command exec xargs watch docker docker-compose podman kubectl ssh uv uvx "
    "poetry pipenv pipx npx conda doas stdbuf caffeinate".split())

# Words that make a command change something, wherever they appear in its arguments.
ACTIONS = {
    "bq": "rm load cp mk update insert truncate undelete cancel extract",
    "dbt": "run build seed snapshot retry clone run-operation",
    "dagster": "launch execute backfill materialize wipe delete start stop",
    "databricks": "run-now submit repair-run delete update reset create start stop restart start-update deploy destroy "
                  "rm cp mkdirs import run cancel-run cancel-all-runs permanent-delete",
    "prefect": "run cancel delete pause resume deploy apply set-concurrency-limit",
    "gcloud": "run execute create delete update submit trigger cancel pause resume deploy rm mv drain import publish",
    "gsutil": "rm mv rsync mb rb rewrite setmeta",
    "az": "create delete update start stop cancel create-run upload import purge",
    "kubectl": "delete apply create scale rollout patch replace edit annotate label cordon drain",
    "alembic": "upgrade downgrade stamp", "flyway": "migrate clean repair undo",
    "glab": "create note comment update delete close reopen merge approve run retry cancel trigger",
    "jira": "create edit comment move assign delete transition", "acli": "create edit comment transition assign delete",
    "dropdb": "", "createdb": "", "dropuser": "", "createuser": "", "pg_restore": "",
}
ACTIONS = {program: set(words.split()) for program, words in ACTIONS.items()}

# Pairs of words, for programs where one word is not enough.
PAIRS = {
    "airflow": [("dags backfill tasks variables connections pools db assets",
                 "trigger backfill delete pause unpause test clear run reset clean migrate upgrade init set add import "
                 "create materialize")],
    "gh": [("run workflow", "rerun cancel delete run enable disable"),
           ("issue pr release gist label repo discussion", "create comment edit close reopen delete merge review lock "
                                                           "unlock transfer pin ready upload")],
}
PAIRS = {program: [(set(a.split()), set(b.split())) for a, b in pairs] for program, pairs in PAIRS.items()}

AWS_SQL = {("athena", "start-query-execution"), ("redshift-data", "execute-statement"),
           ("redshift-data", "batch-execute-statement"), ("rds-data", "execute-statement"),
           ("dynamodb", "execute-statement"), ("logs", "start-query"), ("cloudtrail", "start-query")}
AWS_WRITE = re.compile(r"(?:start|stop|run|create|delete|update|put|terminate|cancel|reset|send|publish|invoke|"
                       r"batch-(?!get)|copy|restore|resume|pause|modify|reboot|remove|add|tag|untag)(?:-|$)")

SQL_FILE = re.compile(r"(?:(?:^|\s)-(?:f|i)\s*|--file(?:name)?[=\s]\s*|<\s*|\.read\s+|\\i\s+)([^\s|;&<>]+\.sql)\b"
                      r"|\bcat\s+([^\s|;&<>]+\.sql)\s+\|", re.I)
HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n(.*?)^[ \t]*\2[ \t]*$", re.S | re.M)
MAX_SQL_FILE = 1_000_000
MAX_DEPTH = 5
MAX_COMMAND = 100_000  # splitting is slow for longer ones, without heredoc text


def program_name(word):
    name = re.split(r"[\\/]", word)[-1].lower()
    name = re.sub(r"\.exe$", "", name)
    return "python" if re.fullmatch(r"python[\d.]*w?", name) else name


def is_known(name):
    return name in SQL_CLIENTS or name in INTERPRETERS or name in WRAPPERS or name in ACTIONS or name in PAIRS \
        or name in ("aws", "curl", "wget", "http", "https")


def tokenize(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    return list(lexer)


def pipelines(command):
    """Split a command line into pipelines, each a list of simple commands (lists of words)."""
    try:
        tokens = tokenize(command)
    except ValueError:  # Unbalanced quotes: look at the bare words instead.
        tokens = tokenize(re.sub(r"['\"\\]", " ", command))
    pipeline, words = [], []
    for token in tokens:
        operator = token and not token.strip("();<>|&\n")
        if not operator or (("<" in token or ">" in token) and "(" not in token):
            words.append(token)
            continue
        pipeline.append(words)
        words = []
        if token not in ("|", "|&"):
            yield [part for part in pipeline if part]
            pipeline = []
    yield [part for part in pipeline + [words] if part]


def programs_in(words):
    """The program a simple command starts. For a wrapper such as docker or env, every word may be one."""
    words = words[next((i for i, word in enumerate(words) if not re.match(r"\w+=", word)), 0):]
    first = program_name(words[0])
    return {program_name(word) for word in words} if first in WRAPPERS else {first}


def substitutions(command):
    """Commands inside $( ) or backticks, which run even within double quotes."""
    text = re.sub(r"\"(?:\\.|[^\"\\])*\"|'[^']*'", lambda m: m.group() if m.group()[0] == '"' else " ", command)
    for match in re.finditer(r"(?<!\\)`([^`]*)`", text):
        yield match.group(1)
    for match in re.finditer(r"\$\((?!\()", text):
        depth, position = 1, match.end()
        while position < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[position], 0)
            position += 1
        yield text[match.end():position - 1]


def check_http(args):
    text = " ".join(args)
    method = re.search(r"(?:^|\s)(?:-X\s*|--request[=\s]|--method[=\s]|-Method\s+)?(GET|HEAD|POST|PUT|PATCH|DELETE)(?=\s|$)", text)
    sends = any(re.match(r"-d|--data|--json|-F|--form|-T|--upload-file|--post-(?:data|file)|--body", a) for a in args)
    method = method.group(1) if method else "POST" if sends and not {"-G", "--get"} & set(args) else "GET"
    label = find_sql_write(text)
    if label or method in ("GET", "HEAD"):
        return label
    if method == "POST" and re.search(r"https?://\S*(?:search|query|graphql|sql|statement)", text, re.I):
        return "a GraphQL mutation" if re.search(r"\bmutation\b", text) else None
    return f"an HTTP {method} request"


def check_aws(args):
    words, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in ("--profile", "--region", "--output", "--endpoint-url", "--query"):
            skip = True
        elif not arg.startswith("-"):
            words.append(arg)
    service, action = (words + ["", ""])[:2]
    if (service, action) in AWS_SQL:
        return find_sql_write(" ".join(args)) or next(filter(None, map(find_sql_write, args)), None)
    if service == "s3":
        upload = action in ("cp", "sync") and len(words) > 3 and words[3].startswith("s3://")
        return f"aws s3 {action}" if action in ("rm", "mv", "mb", "rb") or upload else None
    return f"aws {service} {action}" if AWS_WRITE.match(action) else None


def check_command(words, cwd, depth):
    """Check one simple command. Returns a label, or None."""
    while words and re.match(r"\w+=", words[0]):
        words = words[1:]
    if not words:
        return None
    program, args = program_name(words[0]), words[1:]
    if program in WRAPPERS or (program == "python" and "-m" in args):
        for index, arg in enumerate(args):
            if re.search(r"\s", arg) and program != "python":
                label = check_shell(arg, cwd, depth + 1)
            elif is_known(program_name(arg)) and program_name(arg) not in SHELLS - {"bash", "sh", "zsh"}:
                label = check_command(args[index:], cwd, depth + 1) if depth < MAX_DEPTH else "a deeply nested command"
                if label is None and program_name(arg) not in WRAPPERS:
                    break
            else:
                continue
            if label:
                return label
    if program == "aws":
        return check_aws(args)
    if program in ("curl", "wget", "http", "https"):
        return check_http(args)
    if program == "gh" and args[:1] == ["api"]:
        text = " ".join(args)
        if "graphql" in args:
            return "a GraphQL mutation" if re.search(r"\bmutation\b", text) else None
        method = re.search(r"(?:-X\s*|--method[=\s])(\w+)", text)
        fields = any(re.match(r"-f|-F|--field|--raw-field|--input", a) for a in args)
        method = method.group(1).upper() if method else "POST" if fields else "GET"
        return None if method == "GET" else f"gh api {method}"
    if program in ACTIONS:
        found = next((arg for arg in args if arg in ACTIONS[program]), None)
        if found or not ACTIONS[program]:
            return " ".join(filter(None, (program, found)))
        if program == "gsutil" and "cp" in args and args[-1].startswith("gs://"):
            return "gsutil cp"
    for first, second in PAIRS.get(program, ()):
        nouns = [index for index, arg in enumerate(args) if arg in first]
        found = nouns and next((arg for arg in args[nouns[0] + 1:] if arg in second), None)
        if found:
            return f"{program} {args[nouns[0]]} {found}"
    if program == "bq" and any(re.match(r"--(?:destination_table|replace|append_table)\b", a) for a in args):
        return "a bq query that writes a table"
    if program.startswith("sqlite") and any(re.search(r"^\s*\.(?:import|restore)\b", a, re.M) for a in args):
        return "a sqlite import or restore"
    return None


def check_shell(command, cwd=None, depth=0):
    if depth > MAX_DEPTH:
        return "a deeply nested command"
    bodies = []

    def lift(match):
        bodies.append((match.group(4), not match.group(1)))
        return f" __HEREDOC_{len(bodies) - 1}__ {match.group(3)}\n"

    command = HEREDOC.sub(lift, command.replace("\\\r\n", " ").replace("\\\n", " "))
    if len(command) > MAX_COMMAND:
        return "a very long command"
    inner = list(substitutions(command))
    inner += [part for body, expands in bodies if expands for part in substitutions(body)]
    for part in inner:
        label = check_shell(part, cwd, depth + 1)
        if label:
            return label
    for pipeline in pipelines(command):
        programs = set()
        for words in pipeline:
            label = check_command(words, cwd, depth)
            if label:
                return label
            programs |= programs_in(words)
        words = [word for part in pipeline for word in part]
        text = " ".join(words)
        fed = [bodies[int(n)][0] for n in re.findall(r"__HEREDOC_(\d+)__", text) if int(n) < len(bodies)]
        if programs & SHELLS or "ssh" in programs:
            for body in fed:
                label = check_shell(body, cwd, depth + 1)
                if label:
                    return label
        if not programs & (SQL_CLIENTS | INTERPRETERS):
            continue
        # Only now is quoted text likely to be SQL that runs, and not text to search for or to write down.
        for piece in words + fed:
            label = find_sql_write(piece)
            if label:
                return label
        for match in SQL_FILE.finditer(" | ".join(" ".join(part) for part in pipeline)):
            label = check_file(match.group(1) or match.group(2), cwd)
            if label:
                return label
    return None


def check_file(name, cwd):
    try:
        with open(os.path.join(cwd or ".", os.path.expanduser(name)), encoding="utf-8", errors="replace") as handle:
            label = find_sql_write(handle.read(MAX_SQL_FILE))
    except OSError:
        return f"a SQL file that could not be checked ({name})"
    return label and f"{label} in {name}"


# ---------------------------------------------------------------- MCP tools

READ = set("get list search find read fetch describe show view lookup explain count".split())
CHANGE = set("add create send reply update edit delete remove drop truncate insert upsert merge alter write put patch "
             "assign transition close reopen resolve archive move rename upload publish invite react pause unpause resume "
             "stop start launch submit trigger rerun retry clear cancel kill materialize backfill deploy enable disable "
             "purge wipe set".split())
RUN = set("run execute build post comment".split())  # also used as nouns, as in get_job_run
QUERY = {"query", "queries", "sql", "statement", "statements"}
HARMLESS_RUN = {"report", "reports", "search", "check", "checks", "lint", "test", "tests", "preview", "funnel"}
SQL_FIELDS = re.compile(r"^(?:sql|statements?|command|script|sql_?(?:query|text|statement))$", re.I)
SQL_READ = re.compile(r"\s*(?:SELECT|WITH|SHOW|DESCRIBE|DESC|EXPLAIN|PRAGMA)\b", re.I)
# The app's own controls: task lists, browser tabs and similar.
APP_SERVERS = re.compile(r"^mcp__(?:ccd_|Claude_Browser|claude-in-chrome|computer-use|visualize|Claude_Code_)", re.I)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def fields(value, name=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from fields(item, str(key))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from fields(item, name)
    elif isinstance(value, str):
        yield name, value


def action_words(tool):
    action = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", tool.split("__")[-1])
    return [word for word in re.split(r"[^a-z0-9]+", action.lower()) if word]


def check_mcp(tool, tool_input, cwd):
    words = action_words(tool)
    verb = next((word for word in words if word in READ | CHANGE | RUN), None)
    is_query = bool(QUERY & set(words))
    if not APP_SERVERS.match(tool):
        label = "the tool " + "_".join(words)
        if verb in CHANGE and not (is_query and verb in ("create", "submit", "start", "send")):
            return label
        if verb in RUN and not (is_query or set(words) & (READ | HARMLESS_RUN)
                                or any(SQL_READ.match(text) for text in strings(tool_input))
                                and not (words == ["build"] or "dbt" in tool.lower())):
            return label
        if "dbt" in tool.lower() and words in (["seed"], ["snapshot"], ["clone"]):
            return label
    # A search tool looks for text, so SQL in it is not run, unless a field is explicitly SQL.
    searches = verb in READ and not is_query
    for name, text in fields(tool_input):
        label = check_shell(text, cwd) if name.lower() == "command" else None
        if not label and (not searches or SQL_FIELDS.match(name)):
            label = find_sql_write(text)
        if label:
            return label
    return None


# ---------------------------------------------------------------- Hook

def check(event):
    tool, tool_input = event.get("tool_name") or "", event.get("tool_input") or {}
    if tool.lower() in ("bash", "powershell", "monitor"):
        return check_shell(str(tool_input.get("command") or ""), event.get("cwd"))
    if tool.startswith("mcp__"):
        return check_mcp(tool, tool_input, event.get("cwd"))
    return None


def main():
    try:
        label = check(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        reason = label and (
            f"data-rca read-only guard: this looks like it changes data, runs a job or posts something ({label}). "
            "An investigation should only read. Approve only if you want this exact action to run."
        )
    except Exception as error:  # Never fail open silently.
        reason = f"data-rca read-only guard could not check this call ({type(error).__name__}). Please review it."
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
