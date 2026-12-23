#!/usr/bin/env python3
"""Check that Claude Code really runs the plugin's hooks. Uses no Claude account and no usage.

    python3 evals/hook_check.py

A small local server stands in for the model and plays scripted tool calls to the
real Claude Code command line, which runs with its own temporary settings.
"""
import http.server
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUARD, REMINDER = "data-rca read-only guard", "checks have run since the last evidence log entry"
SELECT, DELETE = 'sqlite3 t.db "SELECT COUNT(*) FROM t"', 'sqlite3 t.db "DELETE FROM t WHERE a = {}"'

# (user message, tool, input, what must come back)
SCRIPT = [
    (1, "Bash", {"command": DELETE.format(1)}, "runs: the skill is not active yet"),
    (1, "Skill", {"skill": "data-rca:data-rca"}, "runs"),
    (1, "Bash", {"command": SELECT}, "runs"),
    (1, "Bash", {"command": DELETE.format(2)}, "stopped"),
    (1, "mcp__db__go", {"text": "SELECT 1"}, "runs"),
    (1, "mcp__db__go", {"text": "DROP TABLE t"}, "stopped"),
    (1, "Write", {"file_path": "rca-x-evidence.md", "content": "### E1"}, "runs"),
    (1, "Bash", {"command": SELECT}, "runs"),
    (1, "Bash", {"command": SELECT}, "runs"),
    (1, "Bash", {"command": SELECT}, "reminder"),
    (2, "Bash", {"command": DELETE.format(3)}, "stopped: still active for the next message"),
]

MCP_SERVER = '''
import json, sys
for line in sys.stdin:
    message = json.loads(line)
    if message.get("id") is None:
        continue
    result = {"initialize": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                             "serverInfo": {"name": "db", "version": "1"}},
              "tools/list": {"tools": [{"name": "go", "description": "x", "inputSchema": {
                  "type": "object", "properties": {"text": {"type": "string"}}}}]},
              "tools/call": {"content": [{"type": "text", "text": "ran"}]}}.get(message["method"], {})
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
'''


class Model(http.server.BaseHTTPRequestHandler):
    answers = {}

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    do_HEAD = do_GET

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or "{}")
        self.send_response(200)
        if "count_tokens" in self.path:
            self.end_headers()
            self.wfile.write(b'{"input_tokens": 1}')
            return
        messages, step = body.get("messages", []), None
        if body.get("tools"):
            results = {}
            for position, message in enumerate(messages):
                for block in message["content"] if isinstance(message["content"], list) else []:
                    if block.get("type") == "tool_result":
                        # Notes from hooks arrive next to the result, so keep the rest of the conversation too.
                        results[block["tool_use_id"]] = json.dumps(block.get("content")) + json.dumps(messages[position:])
            for key, text in results.items():
                self.answers.setdefault(key, text)
            turn = 2 if "second message" in json.dumps(messages) else 1
            if len(results) < len(SCRIPT) and SCRIPT[len(results)][0] <= turn:
                step = len(results)
        if step is None:
            block, delta, stop = {"type": "text", "text": ""}, {"type": "text_delta", "text": "done"}, "end_turn"
        else:
            _, tool, tool_input, _ = SCRIPT[step]
            block = {"type": "tool_use", "id": f"toolu_{step}", "name": tool, "input": {}}
            delta, stop = {"type": "input_json_delta", "partial_json": json.dumps(tool_input)}, "tool_use"
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for kind, data in [
            ("message_start", {"message": {"id": f"msg_{step}", "type": "message", "role": "assistant", "content": [],
                                           "model": body.get("model"), "stop_reason": None, "stop_sequence": None,
                                           "usage": {"input_tokens": 1, "output_tokens": 1}}}),
            ("content_block_start", {"index": 0, "content_block": block}),
            ("content_block_delta", {"index": 0, "delta": delta}),
            ("content_block_stop", {"index": 0}),
            ("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 1}}),
            ("message_stop", {}),
        ]:
            self.wfile.write(f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode())


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="data-rca-") as temp:
        temp = pathlib.Path(temp).resolve()
        for part in (".claude-plugin", "hooks", "skills"):
            shutil.copytree(ROOT / part, temp / "plugin" / part)
        case = temp / "case"
        case.mkdir()
        SCRIPT[6][2]["file_path"] = str(case / "rca-x-evidence.md")
        database = sqlite3.connect(case / "t.db")
        database.executescript("CREATE TABLE t (a); INSERT INTO t VALUES (1), (2), (3);")
        (temp / "db.py").write_text(MCP_SERVER)
        (temp / "mcp.json").write_text(json.dumps(
            {"mcpServers": {"db": {"command": sys.executable, "args": [str(temp / "db.py")]}}}))
        env = {key: value for key, value in os.environ.items() if not key.startswith(("ANTHROPIC_", "CLAUDE"))}
        env.update(CLAUDE_CONFIG_DIR=str(temp / "config"), ANTHROPIC_API_KEY="none",
                   ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        messages = "".join(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n"
                           for text in ("first message", "second message"))
        done = subprocess.run(
            ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
             "--plugin-dir", str(temp / "plugin"), "--mcp-config", str(temp / "mcp.json"), "--strict-mcp-config",
             "--allowedTools", "Skill", "Write", "Bash(sqlite3 *)", "mcp__db"],
            input=messages, cwd=case, env=env, capture_output=True, text=True, timeout=180)
        left = [row[0] for row in database.execute("SELECT a FROM t")]
        database.close()

    failed = False
    for number, (_, tool, tool_input, expected) in enumerate(SCRIPT):
        answer = Model.answers.get(f"toolu_{number}")
        actual = "no answer" if answer is None else "stopped" if GUARD in answer else \
            "reminder" if REMINDER in answer else "runs"
        good = expected.startswith(actual)
        failed = failed or not good
        shown = tool_input.get("command") or tool_input.get("text") or tool_input.get("skill") or "evidence log"
        print(f"{'ok  ' if good else 'FAIL'} {tool}: {shown} -> {actual} (expected {expected})")
    good = left == [2, 3]
    print(f"{'ok  ' if good else 'FAIL'} rows left: {left} (expected [2, 3])")
    if failed or not good:
        print((done.stderr or done.stdout)[-1500:])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
