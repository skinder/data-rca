import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "hooks")]
import guard_cases as cases  # noqa: E402
import sql_guard  # noqa: E402

GUARD = os.path.join(HERE, "..", "hooks", "sql_guard.py")


def label(tool, tool_input, cwd=None):
    return sql_guard.check({"tool_name": tool, "tool_input": tool_input, "cwd": cwd})


class GuardTest(unittest.TestCase):
    def each(self, items, call, asks):
        for item in items:
            with self.subTest(call=item):
                (self.assertIsNotNone if asks else self.assertIsNone)(call(item))

    def test_shell(self):
        self.each(cases.ASK_SHELL, lambda c: label("Bash", {"command": c}), True)
        self.each(cases.PASS_SHELL, lambda c: label("Bash", {"command": c}), False)

    def test_sql(self):
        for call in (lambda s: label("mcp__some_db__run_query", {"statement": s}),
                     lambda s: label("mcp__x__query", {"opts": {"batch": [s]}})):
            self.each(cases.ASK_SQL, call, True)
            self.each(cases.PASS_SQL, call, False)

    def test_tools(self):
        self.each(cases.ASK_TOOLS, lambda c: label(*c), True)
        self.each(cases.PASS_TOOLS, lambda c: label(*c), False)

    def test_sql_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, sql in [("w.sql", "DELETE FROM t;"), ("r.sql", "SELECT 1;")]:
                with open(os.path.join(folder, name), "w") as handle:
                    handle.write(sql)
            asks = ["psql -f w.sql", "sqlite3 x.db < w.sql", "cat w.sql | mysql", "psql -f missing.sql",
                    "sqlite3 x.db '.read w.sql'", "psql --file=w.sql", 'psql -c "$(cat w.sql)"', "mysql -e 'source w.sql'",
                    'Q="$(cat w.sql)"; psql -c "$Q"', "Q=$(cat w.sql); psql -c \"$Q\"", "Invoke-Sqlcmd -InputFile w.sql",
                    "cd . && psql -f w.sql", "Get-Content w.sql | sqlcmd"]
            self.each(asks, lambda c: label("Bash", {"command": c}, folder), True)
            self.each(["psql -f r.sql", "cat w.sql", 'psql -c "$(cat r.sql)"', "mysql -e 'source r.sql'"], lambda c: label("Bash", {"command": c}, folder), False)

    def test_copies_of_a_database(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a.db", "b.db"):
                open(os.path.join(folder, name), "w").close()
            self.assertIsNone(label("Bash", {"command": "cp a.db copy.db"}, folder))
            self.assertIsNotNone(label("Bash", {"command": "cp a.db b.db"}, folder))

    def test_other_tools(self):
        self.assertIsNone(label("Write", {"content": "DELETE FROM t"}))

    def test_script_output(self):
        def run(text):
            return subprocess.run([sys.executable, GUARD], input=text, capture_output=True, text=True).stdout
        event = {"tool_name": "Bash", "tool_input": {"command": "dbt run"}}
        self.assertEqual(json.loads(run(json.dumps(event)))["hookSpecificOutput"]["permissionDecision"], "ask")
        event["tool_input"]["command"] = "ls"
        self.assertEqual(run(json.dumps(event)), "")
        self.assertIn('"ask"', run("not json"))

    def test_large_input_is_fast(self):
        for piece in ["SELECT a FROM t WHERE b = 'x';\n", "UPDATE a ", "SELECT ", "/* ", "INSERT ", "MERGE a b ",
                      "CREATE TEMP ", "LIKE '", "a, ", "COPY t (", "GRANT ALL ",
                      "SET a = ", "UPDATE a JOIN b ", "UPDATE a b c SET d = ", "INTO a FROM b ", "SELECT a INTO ",
                      "UPDATE a, b ", "WHERE a = '", "AND ((a", "STARTSWITH((a", ".write", "IN ('a', "]:
            text = piece * (1_000_000 // len(piece))
            for tool, tool_input in [("mcp__db__query", {"sql": text}), ("Bash", {"command": f'psql -c "{text}"'}),
                                     ("Bash", {"command": f"python3 <<'E'\n{text}\nE"}),
                                     ("Bash", {"command": f'python3 -c "{text[:90_000]}"'})]:
                with self.subTest(piece=piece, tool=tool):
                    start = time.perf_counter()
                    label(tool, tool_input)
                    self.assertLess(time.perf_counter() - start, 3)


if __name__ == "__main__":
    unittest.main()
