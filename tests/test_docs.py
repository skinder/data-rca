"""Check the plugin's own documents: SQL templates run and are filtered, links work, versions agree."""
import json
import pathlib
import re
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "data-rca"
sys.path.insert(0, str(ROOT / "hooks"))
from sql_guard import find_sql_write  # noqa: E402

COLUMNS = ("id, event_date, amount, segment, region, app_version, converted, join_key, loaded_at, load_batch")
PARTITIONED = ("source_table", "target_table", "side_a", "side_b")


def templates():
    for name in ("sql-checks", "drill-down", "reconcile", "job-runs"):
        text = (SKILL / "references" / f"{name}.md").read_text()
        for number, sql in enumerate(re.findall(r"```sql\n(.*?)```", text, re.S), 1):
            yield f"{name} #{number}", sql


class DocsTest(unittest.TestCase):
    def test_templates_run(self):
        db = sqlite3.connect(":memory:")
        for table in PARTITIONED:
            db.execute(f"CREATE TABLE {table} ({COLUMNS})")
            db.execute(f"INSERT INTO {table} VALUES (1,'2025-03-10',5,'A','BR','5.2.0',1,'k','2025-03-11','b')")
        db.execute("CREATE TABLE lookup_table (join_key, name)")
        found = list(templates())
        self.assertGreater(len(found), 15)
        for name, sql in found:
            with self.subTest(template=name):
                if "FULL OUTER JOIN" in sql and sqlite3.sqlite_version_info < (3, 39):
                    continue  # not supported by the SQLite that comes with some older Python versions
                db.execute(sql).fetchall()

    def test_every_partitioned_read_is_filtered(self):
        for name, sql in templates():
            reads = len(re.findall(rf"\b(?:FROM|JOIN)\s+(?:{'|'.join(PARTITIONED)})\b", sql))
            filters = len(re.findall(r"\bevent_date\s*(?:BETWEEN|>=)\s*'", sql))
            with self.subTest(template=name):
                self.assertGreaterEqual(filters, reads)

    def test_templates_pass_the_guard(self):
        for path in SKILL.glob("references/*.md"):
            for sql in re.findall(r"```sql\n(.*?)```", path.read_text(), re.S):
                with self.subTest(file=path.name, sql=sql[:40]):
                    self.assertIsNone(find_sql_write(sql))

    def test_links(self):
        for path in [p for p in ROOT.rglob("*.md") if "results" not in p.parts]:
            for target in re.findall(r"\]\((?!https?:|#)([^)#]+)\)", path.read_text()):
                with self.subTest(file=path.name, link=target):
                    self.assertTrue((path.parent / target).exists())

    def test_version_and_description(self):
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        self.assertIn(f"## {version}", (ROOT / "CHANGELOG.md").read_text())
        description = re.search(r"^description: (.*)$", (SKILL / "SKILL.md").read_text(), re.M).group(1)
        self.assertLessEqual(len(description), 1024)


if __name__ == "__main__":
    unittest.main()
