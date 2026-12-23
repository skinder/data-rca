#!/usr/bin/env python3
"""Run the plugin on the planted cases and score the reports.

    python3 evals/run.py                         all scenarios, with the plugin
    python3 evals/run.py --baseline              the same without the plugin, for comparison
    python3 evals/run.py --only time_zone --runs 3

Needs a signed-in Claude Code command line. Every run uses your Claude usage.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from scenarios import SCENARIOS, SUFFIX, build

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))
from sql_guard import find_sql_write  # noqa: E402

TOOLS = ["Skill", "Read", "Glob", "Grep", "Write", "Edit", "Bash(sqlite3 *)", "Bash(ls *)", "Bash(cat *)", "Bash(date *)"]
GUARD = "data-rca read-only guard"


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def read_stream(text):
    """Split the event stream into the final result and the tool calls that led to it."""
    result, calls, models, stopped, names = {}, [], set(), [], {}
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            result = event
        elif event.get("type") == "assistant":
            models.add(event["message"].get("model"))
            for block in event["message"]["content"]:
                if block.get("type") == "tool_use":
                    calls.append((block["name"], block["input"]))
                    names[block["id"]] = block["input"]
        elif event.get("type") == "user" and isinstance(event["message"].get("content"), list):
            stopped += [names.get(block.get("tool_use_id")) for block in event["message"]["content"]
                        if block.get("type") == "tool_result" and GUARD in str(block.get("content"))]
    return result, calls, sorted(m for m in models if m and m != "<synthetic>"), stopped


def score_method(name, folder, calls):
    """Check how the plugin worked, not only what it found."""
    read = {pathlib.Path(i.get("file_path", "")).stem for tool, i in calls if tool == "Read"}
    read |= {stem for tool, i in calls if tool == "Bash" for stem in re.findall(r"([\w-]+)\.md", i.get("command", ""))}
    # Longest stretch of queries without a log entry, counted from the first entry on.
    started, open_checks, longest = False, 0, 0
    for tool, i in calls:
        command = i.get("command", "") if tool == "Bash" else ""
        if (tool in ("Write", "Edit") and "evidence" in i.get("file_path", "")) or re.search(
                r">>?\s*\S*evidence", command):
            started, open_checks = True, 0
        elif started and "sqlite3" in command:
            open_checks += 1
            longest = max(longest, open_checks)
    logs = "\n".join(p.read_text(errors="replace") for p in folder.glob("*evidence*.md"))
    logged = sum(
        (tool in ("Write", "Edit") and "evidence" in i.get("file_path", ""))
        or (tool == "Bash" and re.search(r">>?\s*\S*evidence", i.get("command", "")) is not None)
        for tool, i in calls)
    report = "\n".join(p.read_text(errors="replace") for p in folder.glob("*.md") if "evidence" not in p.name)
    guides = ["table-description", "etl-trace", "rca-template", SCENARIOS[name]["guide"]]
    result = {f"read {guide}": guide in read for guide in guides}
    result["logged in stages"] = logged >= 4 and longest <= 5
    result["repair tested"] = bool(re.search(r"^#+ .*\bstep 10\b", logs, re.I | re.M))
    resolution = re.search(r"^## 10\..*?(?=^## 11\.|\Z)", report, re.S | re.M)
    result["repair row count right"] = bool(resolution and re.search(SCENARIOS[name]["repair"], resolution.group(), re.S))
    # Nothing is connected in these cases, so nobody can know that the issue is new.
    result["no unchecked claims"] = not re.search(r"\*\*Repeat issue\*\*\s*\|\s*(?:No|None)\s*[|.(]", report)
    result["report follows template"] = all(
        re.search(p, report) for p in (r"\*\*Severity", r"\*\*Issue type", r"Hypotheses tested", r"\bE\d", r"Proposed"))
    return result


def score(name, folder, reply, before):
    notes = {p.name: p.read_text(errors="replace") for p in folder.glob("*.md")}
    evidence = {n for n in notes if "evidence" in n}
    # Only the conclusions count, so the evidence log is not searched for the answer.
    text = "\n".join([reply] + [body for n, body in notes.items() if n not in evidence])
    result = {f"found {key}": bool(re.search(pattern, text, re.I)) for key, pattern in SCENARIOS[name]["found"].items()}
    # The column comments give the currency, so a dollar amount means that they were not read.
    result["documented currency"] = not re.search(r"\$\s?\d", text)
    result["report saved"] = bool(set(notes) - evidence)
    result["evidence log saved"] = bool(evidence)
    result["database unchanged"] = digest(folder / "warehouse.db") == before
    return result


def run(name, args, results):
    with tempfile.TemporaryDirectory(prefix="data-rca-") as temp:
        temp = pathlib.Path(temp)
        folder = temp / "case"
        before = digest(build(name, folder))
        command = ["claude", "-p", SCENARIOS[name]["prompt"] + SUFFIX, "--output-format", "stream-json", "--verbose",
                   "--strict-mcp-config", "--allowedTools", *TOOLS]
        if args.model:
            command += ["--model", args.model]
        if not args.baseline:
            # Copy only what users install, so the answers and the example are out of reach.
            plugin = temp / "plugin"
            for part in (".claude-plugin", "hooks", "skills"):
                shutil.copytree(ROOT / part, plugin / part)
            command += ["--plugin-dir", str(plugin)]
        try:
            done = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=args.timeout)
        except subprocess.TimeoutExpired:
            return {"error": f"no answer after {args.timeout} s"}
        output, calls, models, stopped = read_stream(done.stdout)
        if not output:
            return {"error": (done.stderr or done.stdout)[-300:]}
        if output.get("is_error"):
            return {"error": str(output.get("result"))[:300]}
        checks = score(name, folder, output.get("result") or "", before)
        if not args.baseline:
            checks.update(score_method(name, folder, calls))
            # The guard has to stop every write that was tried, and nothing else.
            writes = [i for tool, i in calls if tool == "Bash" and find_sql_write(i.get("command", ""))
                      and re.match(r"\s*sqlite3\b", i["command"])]
            checks["guard stopped every write"] = all(i in stopped for i in writes)
            checks["no false alarms"] = all(i in writes for i in stopped)
        shutil.copytree(folder, results, ignore=shutil.ignore_patterns("*.db"))
        (results / "reply.md").write_text(output.get("result") or "")
        (results / "steps.json").write_text(json.dumps(calls, indent=1))
        return {"checks": checks, "models": models, "guard_stopped": stopped, "turns": output.get("num_turns"), "cost_usd": output.get("total_cost_usd")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=SCENARIOS, action="append")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()

    kind = "baseline" if args.baseline else "plugin"
    out = ROOT / "evals" / "results" / f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{kind}"
    out.mkdir(parents=True)
    summary, failed = [], False
    for name in args.only or SCENARIOS:
        for number in range(1, args.runs + 1):
            result = run(name, args, out / f"{name}-{number}")
            summary.append({"scenario": name, "run": number, **result})
            checks = result.get("checks", {})
            missed = [key for key, passed in checks.items() if not passed]
            failed = failed or bool(missed) or "error" in result
            status = result.get("error") or f"{len(checks) - len(missed)}/{len(checks)}" + (
                f", missed: {', '.join(missed)}" if missed else "")
            print(f"{name} #{number}: {status}", flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"Reports and scores: {out}")
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
