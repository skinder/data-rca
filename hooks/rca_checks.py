#!/usr/bin/env python3
"""PostToolUse checks for the data-rca skill. They only add a note for Claude and never block.

1. During the analysis: a reminder when several checks have run without an evidence log entry.
2. When the report is saved: numbers that are not in the evidence log, and missing parts.
"""
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import time

from sql_guard import INTERPRETERS, SQL_CLIENTS, pipelines, programs_in, strings

LIMIT = 3            # checks allowed between log entries
LIMIT_BEFORE = 6     # before the log exists, while describing tables
EVIDENCE = re.compile(r"evidence[^/\\]*\.md$", re.I)
REPORT = re.compile(r"(?:^|[/\\])rca-[^/\\]*\.md$", re.I)
READS_DATA = re.compile(r"\bSELECT\b[\s\S]{1,2000}?\bFROM\b", re.I)


def written_files(tool, tool_input):
    if tool in ("Write", "Edit"):
        return [str(tool_input.get("file_path") or "")]
    if tool in ("Bash", "PowerShell"):
        return re.findall(r">>?\s*[\"']?([^\s\"'<>|;&]+\.md)", str(tool_input.get("command") or ""))
    return []


def is_check(tool, tool_input):
    """Is this a query on the data? Tests, scripts and web requests do not count, unless they contain one."""
    if tool in ("Bash", "PowerShell"):
        command = str(tool_input.get("command") or "")
        programs = {name for pipeline in pipelines(command[:20_000]) for words in pipeline for name in programs_in(words)}
        return bool(programs & SQL_CLIENTS or programs & (INTERPRETERS | {"curl", "aws"}) and READS_DATA.search(command))
    return tool.startswith("mcp__") and any(READS_DATA.search(text) for text in strings(tool_input))


def log_reminder(session, wrote_log, checked):
    name = "data-rca-" + hashlib.sha256(session.encode()).hexdigest()[:16] + ".json"
    path = pathlib.Path(tempfile.gettempdir()) / name
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {"open": 0, "started": False}
    if wrote_log:
        state = {"open": 0, "started": True}
    elif checked:
        state["open"] += 1
    path.write_text(json.dumps(state))
    if checked and state["open"] >= (LIMIT if state["started"] else LIMIT_BEFORE):
        return (f"data-rca: {state['open']} checks have run since the last evidence log entry. "
                f"Append them to the evidence log now, before running another query. "
                f"The time is {time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC.")
    return None


def numbers(text):
    """Numbers of three or more digits, without dates, times and version numbers."""
    text = re.sub(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d])", lambda m: re.sub(r"\s", "", m.group()), text)
    text = re.sub(r"\d{4}-\d{2}(?:-\d{2})?|\d{1,2}:\d{2}(?::\d{2})?|\d+(?:\.\d+){2,}", " ", text)
    found = {}
    for raw in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text):
        plain = raw.rstrip(",").replace(",", "")
        if len(plain.split(".")[0]) >= 3 and not re.fullmatch(r"(?:19|20)\d\d", plain):
            found[raw.rstrip(",")] = plain
    return found


def known(plain, evidence):
    decimals = len(plain.partition(".")[2])
    return any(abs(value - float(plain)) <= 0.5 * 10 ** -decimals + 1e-9 for value in evidence)


def review_report(path):
    # Only the log that belongs to this report counts. Others in the folder are about other issues.
    own = path.with_name(path.stem + "-evidence.md")
    if not own.is_file():
        return (f"data-rca: the evidence log of this report should be {own.name}, but there is no such file. "
                "Rename the log to match, or create it from the checks you ran.")
    report = path.read_text(encoding="utf-8", errors="replace")
    log = own.read_text(encoding="utf-8", errors="replace")
    evidence = {float(plain) for plain in numbers(log).values()}
    missing = [raw for raw, plain in numbers(report).items() if not known(plain, evidence)]
    notes = []
    if missing:
        notes.append("These numbers are not in the evidence log: " + ", ".join(missing[:20])
                     + ". For each one, run or repeat the query and log it, or correct or remove the number.")
    unknown = re.search(r"\*\*Confidence[^|\n]*\*\*[\s|:]*Unknown\b", report, re.I)
    if not unknown and not re.search(r"^#+ .*\bstep 10\b", log, re.I | re.M):
        notes.append("The evidence log has no entry for step 10. Test the proposed repair with SELECT statements, "
                     "log the result, and correct the repair if needed.")
    parts = {"Severity": r"\*\*Severity", "Issue type": r"\*\*Issue type", "Root cause": r"^#+ .*Root cause", "Actions": r"^#+ .*Actions",
             "evidence references (E1, E2)": r"\bE\d"}
    if not unknown:
        parts["Proposed or Done status"] = r"\bProposed\b|\bDone\b"
    absent = [name for name, pattern in parts.items() if not re.search(pattern, report, re.I | re.M)]
    if absent:
        notes.append("Missing from the report template: " + ", ".join(absent) + ".")
    return "data-rca report check. " + " ".join(notes) if notes else None


def main():
    event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    tool, tool_input = event.get("tool_name") or "", event.get("tool_input") or {}
    files = written_files(tool, tool_input)
    wrote_log = any(EVIDENCE.search(name) for name in files)
    notes = [log_reminder(str(event.get("session_id") or ""), wrote_log, is_check(tool, tool_input))]
    for name in files:
        path = pathlib.Path(os.path.join(event.get("cwd") or ".", name))
        if REPORT.search(name) and not EVIDENCE.search(name) and path.is_file():
            notes.append(review_report(path))
    notes = [note for note in notes if note]
    if notes:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse", "additionalContext": "\n".join(notes)}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # A failed reminder must not disturb the analysis.
        print(f"data-rca check skipped: {error}", file=sys.stderr)
