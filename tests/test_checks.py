import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = pathlib.Path(self.temp.name)
        self.session = str(uuid.uuid4())

    def tearDown(self):
        self.temp.cleanup()

    def call(self, tool, **tool_input):
        event = {"session_id": self.session, "cwd": str(self.folder), "tool_name": tool, "tool_input": tool_input}
        done = subprocess.run([sys.executable, ROOT / "hooks" / "rca_checks.py"], input=json.dumps(event),
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""

    def query(self):
        return self.call("Bash", command="sqlite3 x.db 'SELECT 1'")

    def test_log_reminder(self):
        self.call("Write", file_path="rca-x-evidence.md")
        self.assertEqual([bool(self.query()) for _ in range(4)], [False, False, True, True])
        self.call("Bash", command="cat >> rca-x-evidence.md <<'EOF'\nE2\nEOF")
        self.assertEqual(self.query(), "")
        self.assertEqual(self.call("Bash", command="ls"), "")

    def test_report_numbers(self):
        (self.folder / "rca-x-evidence.md").write_text("### E1 | step 10 | x\n84 rows, 31,801.42 EUR, 20436 rows")
        report = self.folder / "rca-x.md"
        good = "**Severity** **Issue type** Hypotheses tested E1 Proposed\n2025-03-10 01:00, version 5.10.200\n"
        report.write_text(good + "31,801 EUR and 20,436 rows")
        self.assertEqual(self.call("Write", file_path=str(report)), "")
        report.write_text(good + "20,434 rows")
        self.assertIn("20,434", self.call("Edit", file_path=str(report)))

    def test_missing_parts(self):
        (self.folder / "rca-x-evidence.md").write_text("### E1 | step 4 | x")
        (self.folder / "rca-x.md").write_text("Something broke")
        note = self.call("Bash", command="cat > rca-x.md <<'EOF'\nSomething broke\nEOF")
        for part in ("step 10", "Severity", "Hypotheses"):
            self.assertIn(part, note)

    def test_example_report_passes(self):
        path = ROOT / "examples" / "rca-2025-03-24-android-revenue.md"
        self.assertEqual(self.call("Edit", file_path=str(path)), "")


if __name__ == "__main__":
    unittest.main()
