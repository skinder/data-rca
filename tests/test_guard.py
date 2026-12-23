import json
import os
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(__file__), "..", "hooks", "sql_guard.py")


def decision(tool, tool_input, cwd=None):
    event = {"tool_name": tool, "tool_input": tool_input, "cwd": cwd}
    out = subprocess.run([sys.executable, GUARD], input=json.dumps(event), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] if out.stdout.strip() else None


SQL_WRITES = [
    "INSERT INTO t VALUES (1)", "insert overwrite table t select 1", "INSERT ds.t (a) VALUES (1)",
    "UPDATE t SET a = 1", "UPDATE t AS x\nSET a = 1 WHERE b = 2", "DELETE FROM t", "DELETE ds.t WHERE true",
    "MERGE INTO t USING s ON t.id = s.id WHEN MATCHED THEN DELETE", "MERGE ds.t x USING s ON 1=1",
    "DROP TABLE t", "drop materialized view v", "TRUNCATE TABLE t", "TRUNCATE t", "ALTER TABLE t ADD c INT",
    "CREATE OR REPLACE TABLE t AS SELECT 1", "CREATE TEMP TABLE t (a INT)", "SELECT * INTO t2 FROM t",
    "GRANT SELECT ON t TO u", "COPY INTO t FROM @s", "COPY t FROM '/tmp/x'", "CALL cleanup()", "EXEC sp_x 1",
    "EXECUTE IMMEDIATE 'x'", "SELECT 1; DELETE FROM t", "WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d",
    "EXPLAIN ANALYZE DELETE FROM t", "DELETE /* x */ FROM t", "SELECT '--', 1; DELETE FROM t",
    "DELETE\\nFROM t", "DELETE -- x\nFROM t",
]
SQL_READS = [
    "SELECT * FROM t WHERE event_date = '2025-01-01'", "SELECT updated_at, deleted, is_insert FROM t",
    "SELECT REPLACE(a, 'x', 'y'), TRUNCATE(b, 2), INSERT(c, 1, 2, 'z') FROM t", "SHOW CREATE TABLE t",
    "DESCRIBE TABLE t", "SHOW TABLES LIKE 'x'", "EXPLAIN SELECT 1", "WITH a AS (SELECT 1 AS x) SELECT x FROM a",
    "SELECT create_time, table_name FROM information_schema.tables", "SELECT COUNT(*) FROM t WHERE op = 'DELETE'",
    "SELECT date_trunc('day', ts) FROM t",
]


class GuardTest(unittest.TestCase):
    def test_sql_through_any_mcp_tool(self):
        for sql in SQL_WRITES:
            with self.subTest(sql=sql):
                self.assertEqual(decision("mcp__some_db__run", {"statement": sql}), "ask")
                self.assertEqual(decision("mcp__x__q", {"opts": {"batch": [sql]}}), "ask")
        for sql in SQL_READS:
            with self.subTest(sql=sql):
                self.assertIsNone(decision("mcp__some_db__run", {"statement": sql}))

    def test_searches_in_plain_words_pass(self):
        for text in ["drop in revenue", "update on revenue dashboard", "missing data after merge", "delete events",
                     "call with finance team", "grant access to dashboard", "how to update the data set"]:
            with self.subTest(text=text):
                self.assertIsNone(decision("mcp__slack__search", {"query": text}))

    def test_tool_names(self):
        self.assertEqual(decision("mcp__db__delete_rows", {"table": "t"}), "ask")
        self.assertEqual(decision("mcp__airflow__trigger_dag_run", {"dag_id": "x"}), "ask")
        self.assertEqual(decision("mcp__db__dropTable", {"name": "t"}), "ask")
        for name in ["mcp__db__list_tables", "mcp__airflow__get_dag_runs", "mcp__db__describe_table"]:
            self.assertIsNone(decision(name, {"table": "t"}))

    def test_shell(self):
        for command in ['sqlite3 x.db "DELETE FROM t"', "psql -c 'update t set a=1'", "bq rm -f ds.t",
                        "bq query --destination_table=ds.t 'select 1'", "dbt run -s model", "dropdb x",
                        "airflow dags trigger load", "gh run rerun 12", "psql <<'E'\ndrop table t;\nE",
                        "python3 -c \"c.execute('TRUNCATE TABLE t')\""]:
            with self.subTest(command=command):
                self.assertEqual(decision("Bash", {"command": command}), "ask")
        for command in ['sqlite3 x.db "SELECT * FROM t"', 'git grep -n "INSERT INTO fct"', "grep -r 'DROP TABLE' models",
                        "git log --oneline -- update.sql", "bq show ds.t", "dbt source freshness", "gh run list",
                        "airflow dags list-runs -d x", "cat build.sql", "ls"]:
            with self.subTest(command=command):
                self.assertIsNone(decision("Bash", {"command": command}))

    def test_notes_in_markdown_pass(self):
        note = "cat >> rca-x-evidence.md <<'EOF'\n```sql\nDELETE FROM t;\n```\nran sqlite3\nEOF"
        self.assertIsNone(decision("Bash", {"command": note}))
        self.assertIsNone(decision("Bash", {"command": note.replace(">> rca-x-evidence.md <<'EOF'", "<<'EOF' >> a.md")}))
        for command in [note + "\nsqlite3 x.db 'DROP TABLE t'", note.replace("'EOF'", "EOF"),
                        "sqlite3 x.db <<'EOF'\nDELETE FROM t;\nEOF",
                        "cat <<'EOF' | sqlite3 x.db\nDELETE FROM t;\nEOF"]:
            with self.subTest(command=command):
                self.assertEqual(decision("Bash", {"command": command}), "ask")

    def test_sql_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, sql in [("w.sql", "DELETE FROM t;"), ("r.sql", "SELECT 1;")]:
                with open(os.path.join(folder, name), "w") as handle:
                    handle.write(sql)
            for command in ["psql -f w.sql", "sqlite3 x.db < w.sql", "cat w.sql | mysql", "psql -f missing.sql"]:
                with self.subTest(command=command):
                    self.assertEqual(decision("Bash", {"command": command}, folder), "ask")
            self.assertIsNone(decision("Bash", {"command": "psql -f r.sql"}, folder))

    def test_other_tools_and_bad_input(self):
        self.assertIsNone(decision("Write", {"content": "DELETE FROM t"}))
        out = subprocess.run([sys.executable, GUARD], input="not json", capture_output=True, text=True)
        self.assertIn('"ask"', out.stdout)


if __name__ == "__main__":
    unittest.main()
