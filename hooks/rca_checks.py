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

from sql_guard import SQL_RUNNER, strings

LIMIT = 3            # checks allowed between log entries
LIMIT_BEFORE = 6     # before the log exists, while describing tables
EVIDENCE = re.compile(r"[^\s\"'<>|;&]*evidence[^\s\"'<>|;&]*\.md", re.I)
REPORT = re.compile(r"(?:^|/)rca-[^/\s\"'<>|;&]*\.md$", re.I)


def written_files(tool, tool_input):
    if tool in ("Write", "Edit"):
        return [str(tool_input.get("file_path") or "")]
    if tool in ("Bash", "PowerShell"):
        return re.findall(r">>?\s*[\"']?([^\s\"'<>|;&]+\.md)", str(tool_input.get("command") or ""))
    return []


def is_check(tool, tool_input):
    if tool in ("Bash", "PowerShell"):
        return bool(SQL_RUNNER.search(str(tool_input.get("command") or "")))
    return tool.startswith("mcp__") and any(re.search(r"\bSELECT\b", text, re.I) for text in strings(tool_input))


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
                "Append them to the evidence log now, before running another query.")
    return None


def numbers(text):
    """Numbers of three or more digits, without dates, times and version numbers."""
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
    logs = sorted(path.parent.glob("*evidence*.md"))
    if not logs:
        return "data-rca: the report has no evidence log next to it. Create the log from the checks you ran."
    report = path.read_text(encoding="utf-8", errors="replace")
    log = "\n".join(item.read_text(encoding="utf-8", errors="replace") for item in logs)
    evidence = {float(plain) for plain in numbers(log).values()}
    missing = [raw for raw, plain in numbers(report).items() if not known(plain, evidence)]
    notes = []
    if missing:
        notes.append("These numbers are not in the evidence log: " + ", ".join(missing[:20])
                     + ". For each one, run or repeat the query and log it, or correct or remove the number.")
    if not re.search(r"^#+ .*\bstep 10\b", log, re.I | re.M):
        notes.append("The evidence log has no entry for step 10. Test the proposed repair with SELECT statements, "
                     "log the result, and correct the repair if needed.")
    parts = {"Severity": r"\*\*Severity", "Issue type": r"\*\*Issue type", "Hypotheses tested": r"Hypotheses tested",
             "evidence references (E1, E2)": r"\bE\d", "Proposed or Done status": r"\bProposed\b|\bDone\b"}
    absent = [name for name, pattern in parts.items() if not re.search(pattern, report)]
    if absent:
        notes.append("Missing from the report template: " + ", ".join(absent) + ".")
    return "data-rca report check. " + " ".join(notes) if notes else None


def main():
    event = json.load(sys.stdin)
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
