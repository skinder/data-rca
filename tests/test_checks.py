import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent

GOOD = "**Severity** **Issue type** E1 Proposed\n## 9. Root cause\n## 11. Actions\n"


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
        good = GOOD + "2025-03-10 01:00, version 5.10.200\n"
        report.write_text(good + "31,801 EUR and 20,436 rows")
        self.assertEqual(self.call("Write", file_path=str(report)), "")
        report.write_text(good + "20,434 rows")
        self.assertIn("20,434", self.call("Edit", file_path=str(report)))

    def test_missing_parts(self):
        (self.folder / "rca-x-evidence.md").write_text("### E1 | step 4 | x")
        (self.folder / "rca-x.md").write_text("Something broke")
        note = self.call("Bash", command="cat > rca-x.md <<'EOF'\nSomething broke\nEOF")
        for part in ("step 10", "Severity", "Root cause"):
            self.assertIn(part, note)

    def test_only_the_matching_log_counts(self):
        (self.folder / "rca-a-evidence.md").write_text("### E1 | step 10 | x\n5432 rows")
        report = self.folder / "rca-b.md"
        report.write_text(GOOD + "5432 rows")
        self.assertIn("rca-b-evidence.md", self.call("Write", file_path=str(report)))
        (self.folder / "rca-b-evidence.md").write_text("### E1 | step 10 | x")
        self.assertIn("5432", self.call("Write", file_path=str(report)))

    def test_unknown_cause_needs_no_repair(self):
        (self.folder / "rca-x-evidence.md").write_text("### E1 | step 7 | x")
        report = self.folder / "rca-x.md"
        report.write_text("| **Confidence in root cause** | Unknown |\n" + GOOD.replace("Proposed", ""))
        self.assertEqual(self.call("Write", file_path=str(report)), "")

    def test_only_data_queries_count(self):
        self.call("Write", file_path="rca-x-evidence.md")
        for command in ["python3 -m unittest", "node build.js", "curl https://h/x", "grep -r sqlite3 ."] * 2:
            self.assertEqual(self.call("Bash", command=command), "")
        for _ in range(3):
            note = self.call("Bash", command="python3 -c \"db.execute('SELECT a FROM t')\"")
        self.assertRegex(note, r"3 checks .* \d{4}-\d\d-\d\d \d\d:\d\d UTC")

    def test_paths_and_spaced_numbers(self):
        sys.path.insert(0, str(ROOT / "hooks"))
        import rca_checks
        self.assertTrue(rca_checks.REPORT.search(r"C:\work\rca-x.md"))
        self.assertTrue(rca_checks.EVIDENCE.search(r"C:\work\rca-x-evidence.md"))
        self.assertFalse(rca_checks.EVIDENCE.search(r"C:\evidence\rca-x.md"))
        found = rca_checks.numbers("6 350 rows, 6\u202f351, 6,352")
        self.assertEqual({value for value, _ in found.values()}, {6350, 6351, 6352})

    def test_rounded_numbers(self):
        (self.folder / "rca-x-evidence.md").write_text("### E1 | step 10 | x\n142,000 EUR, 117,612 EUR, 1,254,300 rows")
        report = self.folder / "rca-x.md"
        report.write_text(GOOD + "142k EUR against 118K EUR, 1.25M rows, 1.25 million, 117.6k")
        self.assertEqual(self.call("Write", file_path=str(report)), "")
        report.write_text(GOOD + "143k EUR and 1.24M rows")
        note = self.call("Write", file_path=str(report))
        self.assertIn("143k, 1.24M.", note)

    def test_example_report_passes(self):
        path = ROOT / "examples" / "rca-2025-03-24-android-revenue.md"
        self.assertEqual(self.call("Edit", file_path=str(path)), "")


if __name__ == "__main__":
    unittest.main()
