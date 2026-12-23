#!/usr/bin/env python3
"""PreToolUse guard for the data-rca skill.

Asks the user to confirm when a tool call looks like it changes data. It is a
safety net, not a security boundary: it cannot see writes hidden inside stored
functions, scripts or dynamically built SQL. Use a read-only database account.
"""
import json
import os
import re
import sys

NAME = r"[\w.$#`\"\[\]:-]+"
OBJECT = (
    r"(?:TABLE|VIEW|INDEX|SCHEMA|DATABASE|COLUMN|FUNCTION|PROCEDURE|TRIGGER|SEQUENCE|TYPE|ROLE|USER|"
    r"STAGE|STREAM|TASK|PIPE|WAREHOUSE|POLICY|PARTITION|CONSTRAINT|CATALOG|MODEL|EXTENSION|KEYSPACE)"
)
MODIFIER = (
    r"(?:(?:TEMP|TEMPORARY|TRANSIENT|EXTERNAL|MATERIALIZED|UNIQUE|GLOBAL|LOCAL|UNLOGGED|VIRTUAL|SECURE|"
    r"DYNAMIC|CLUSTERED|NONCLUSTERED|FOREIGN|RECURSIVE|SNAPSHOT|ICEBERG|HYBRID)\s+)*"
)
START = r"(?:^|[;\"'(])\s*"

SQL_WRITES = [
    ("INSERT", rf"\bINSERT\s+(?:INTO|OVERWRITE|IGNORE|OR\s+\w+\s+INTO)\b"
               rf"|\bINSERT\s+{NAME}\s*(?:\(|VALUES\b|SELECT\b|DEFAULT\b)"),
    ("UPDATE", r"\bUPDATE\s[^;]{1,2000}?\bSET\s+[^=;]{1,200}="),
    ("DELETE", rf"\bDELETE\s+FROM\b|\bDELETE\s+{NAME}\s+(?:WHERE|FROM)\b"),
    ("MERGE", rf"\bMERGE\s+INTO\b|\bMERGE\s+{NAME}\s[^;]{{0,500}}?\bUSING\b"),
    ("TRUNCATE", rf"\bTRUNCATE\s+TABLE\b|{START}TRUNCATE\s+{NAME}\s*(?:$|[;,\"']|CASCADE\b|RESTART\b)"),
    ("DROP", rf"\b(?:DROP|UNDROP)\s+{MODIFIER}{OBJECT}\b"),
    ("ALTER", rf"\bALTER\s+{MODIFIER}{OBJECT}\b|\bRENAME\s+TABLE\b"),
    ("CREATE", rf"\bCREATE\s+(?:OR\s+(?:REPLACE|ALTER)\s+)?{MODIFIER}{OBJECT}\b"),
    ("REPLACE", r"\bREPLACE\s+INTO\b"),
    ("SELECT INTO", rf"\bINTO\s+(?:OUTFILE|DUMPFILE)\b|\bINTO\s+{NAME}\s+FROM\b"),
    ("GRANT or REVOKE", r"\b(?:GRANT|REVOKE)\s+(?:ALL|SELECT|INSERT|UPDATE|DELETE|USAGE|ROLE|OWNERSHIP|"
                        r"EXECUTE|CREATE|MODIFY|TRUNCATE|REFERENCES)\b"),
    ("bulk load or export", rf"\bCOPY\s+INTO\b|\bCOPY\s+{NAME}\s*(?:\([^)]*\)\s*)?(?:FROM|TO)\b"
                            r"|\bLOAD\s+DATA\b|\bEXPORT\s+DATA\b|\bUNLOAD\s*\("),
    ("stored procedure or dynamic SQL", rf"\bEXECUTE\s+IMMEDIATE\b|{START}CALL\s+{NAME}\s*\("
                                        rf"|{START}EXEC(?:UTE)?\s+{NAME}"),
]
SQL_WRITES = [(label, re.compile(rx, re.I)) for label, rx in SQL_WRITES]

# Shell commands that can run SQL. Others, such as grep or git, are not checked for SQL text.
SQL_RUNNER = re.compile(
    r"(?<![\w-])(?:psql|mysql|mariadb|sqlite3?|duckdb|bq|snowsql|snow|sqlcmd|bcp|clickhouse(?:-client)?|"
    r"trino|presto|athena|redshift-data|rds-data|databricks|dbsqlcli|beeline|hive|spark-sql|spark-submit|pyspark|"
    r"sqlplus|sqlcl|usql|pgcli|mycli|litecli|cockroach|dbt|curl|wget|python[\d.]*|node|ruby|perl|php|Rscript|"
    r"Invoke-Sqlcmd)(?![\w-])", re.I)

SHELL_WRITES = [
    ("a bq command that changes data", r"\bbq\b[^|;&]*\s(?:rm|load|cp|mk|update|insert|truncate|undelete)\b"
                                       r"|\bbq\b[^|;&]*--(?:destination_table|replace|append_table)\b"),
    ("a dbt command that builds tables", r"\bdbt\b[^|;&]*\s(?:run|build|seed|snapshot|retry|clone|run-operation)\b"),
    ("an Airflow command that changes runs", r"\bairflow\s+(?:dags\s+(?:trigger|backfill|delete|pause|unpause)"
                                             r"|tasks\s+(?:clear|run)|backfill\s+create|db\s+\w+)\b"),
    ("a job rerun", r"\bgh\s+(?:run\s+(?:rerun|cancel|delete)|workflow\s+(?:run|enable|disable))\b"
                    r"|\bdatabricks\s+jobs\s+(?:run-now|submit|repair-run|delete|update|reset|cancel-\S+)"),
    ("a database create or drop command", r"(?<![\w-])(?:dropdb|createdb|pg_restore|dropuser|createuser)(?![\w-])"),
    ("a sqlite import or restore", r"\bsqlite3\b[\s\S]*\.(?:import|restore)\b"),
]
SHELL_WRITES = [(label, re.compile(rx, re.I)) for label, rx in SHELL_WRITES]

SQL_FILE = re.compile(
    r"(?:(?:^|\s)-(?:f|i)\s*|--file(?:name)?[=\s]\s*|<\s*|\.read\s+|\\i\s+)[\"']?([^\s\"'|;&<>]+\.sql)\b"
    r"|\bcat\s+[\"']?([^\s\"'|;&<>]+\.sql)[\"']?\s*\|", re.I)

TOOL_VERB = re.compile(r"(?:^|[_-])(?:insert|update|upsert|delete|drop|truncate|merge|alter|trigger|rerun|retry|clear)(?=$|[_-])", re.I)
TOOL_NOUN = re.compile(r"(?:^|[_-])(?:table|row|record|dataset|partition|schema|database|dag|dagrun|run|job|task_?instance)s?(?=$|[_-])", re.I)

SHELL_TOOLS = {"bash", "powershell", "monitor"}
MAX_SQL_FILE = 1_000_000


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def variants(text):
    """The text as written, and with comments and escaped line breaks removed.

    Both are checked, because a comment marker inside a string can hide a real
    statement, and a comment can split a keyword pair.
    """
    yield text
    plain = re.sub(r"\\[nrt]", " ", text)
    plain = re.sub(r"/\*.*?\*/", " ", plain, flags=re.S)
    plain = re.sub(r"--[^\n]*", " ", plain)
    if plain != text:
        yield plain


def find_sql_write(text):
    for candidate in variants(text):
        # SHOW CREATE TABLE only reads metadata.
        candidate = re.sub(r"\bSHOW\s+CREATE\b", "SHOW", candidate, flags=re.I)
        for label, pattern in SQL_WRITES:
            if pattern.search(candidate):
                return label
    return None


def without_notes(command):
    """Drop text that is only written to a Markdown file, such as an evidence log entry.

    Only quoted heredocs qualify, because the shell runs nothing inside them.
    """
    target = r">>?[ \t]*(?:\"[^\"\n$`]+\.md\"|'[^'\n]+\.md'|[^\s\"'<>|;&$`()]+\.md)"
    marker = r"<<-?[ \t]*(?P<q>['\"])(?P<end>\w+)(?P=q)"
    return re.sub(
        rf"(?m)^[ \t]*cat[ \t]*(?:{target}[ \t]*{marker}|{marker.replace('<q>', '<r>').replace('=q', '=r').replace('<end>', '<stop>')}[ \t]*{target})"
        rf"[ \t]*\n(?:.*\n)*?[ \t]*(?(end)(?P=end)|(?P=stop))[ \t]*(?=\n|$)",
        "", command)


def check_shell(command, cwd):
    command = without_notes(command)
    for label, pattern in SHELL_WRITES:
        if pattern.search(command):
            return label
    if not SQL_RUNNER.search(command):
        return None
    label = find_sql_write(command)
    if label:
        return label
    for match in SQL_FILE.finditer(command):
        name = match.group(1) or match.group(2)
        path = os.path.join(cwd or ".", os.path.expanduser(name))
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                label = find_sql_write(handle.read(MAX_SQL_FILE))
        except OSError:
            return f"a SQL file that could not be checked ({name})"
        if label:
            return f"{label} in {name}"
    return None


def check(event):
    tool = event.get("tool_name") or ""
    tool_input = event.get("tool_input") or {}
    if tool.lower() in SHELL_TOOLS:
        return check_shell(str(tool_input.get("command") or ""), event.get("cwd"))
    if tool.startswith("mcp__"):
        action = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", tool.split("__")[-1])
        if TOOL_VERB.search(action) and TOOL_NOUN.search(action):
            return f"the tool {action}"
        for text in strings(tool_input):
            label = find_sql_write(text)
            if label:
                return label
    return None


def main():
    try:
        label = check(json.load(sys.stdin))
        reason = label and (
            f"data-rca read-only guard: this looks like it changes data or runs a job ({label}). "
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
