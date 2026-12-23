"""Calls that the guard must ask about, and calls that it must let through."""

ASK_SHELL = [
    # SQL through a client
    'sqlite3 x.db "DELETE FROM t"', "psql -c 'update t set a=1'", "psql <<'E'\ndrop table t;\nE",
    "sqlite3 x.db <<'EOF'\nDELETE FROM t;\nEOF", "cat <<'EOF' | sqlite3 x.db\nDELETE FROM t;\nEOF",
    'echo "DELETE FROM t" | psql', "python3 -c \"c.execute('TRUNCATE TABLE t')\"", "dropdb x",
    'cd etl && sqlite3 x.db "DROP TABLE t"', "PGPASSWORD=x psql -c 'VACUUM FULL t'", "sqlite3 x.db '.restore b.db'",
    "aws athena start-query-execution --query-string 'DROP TABLE t'",
    "aws redshift-data execute-statement --sql 'DELETE FROM t'", "snowsql -q 'REMOVE @stage/x'",
    # Jobs
    "bq rm -f ds.t", "bq query --destination_table=ds.t 'select 1'", "dbt run -s model", "cd x; dbt build",
    "poetry run dbt seed", "python -m airflow dags trigger load", "airflow dags trigger load",
    "airflow tasks test load extract 2025-03-10", "airflow dags test load 2025-03-10", "airflow dags pause load",
    "airflow tasks clear load", "gh run rerun 12", "gh workflow run x.yml", "aws glue start-job-run --job-name x",
    "aws --profile p glue start-job-run --job-name x", "aws stepfunctions start-execution --state-machine-arn x",
    "dagster job launch -j x", "dagster asset materialize --select x", "prefect deployment run flow/x",
    "databricks jobs run-now 12", "databricks bundle run x", "docker exec db psql -c 'DROP TABLE t'",
    "kubectl exec pod -- airflow dags trigger x", 'ssh host "dbt run"', 'bash -c "dbt run"', "bash <<'EOF'\ndbt run\nEOF",
    'echo "$(dbt run)"', "echo `dbt run`", "ls | xargs -I{} dbt run -s {}", "time dbt run",
    "gcloud dataflow jobs cancel x", "alembic upgrade head",
    # Files and services
    "aws s3 rm s3://b/k", "aws s3 cp x.csv s3://b/k", "gsutil rm gs://b/k",
    "curl -X POST https://airflow/api/v1/dags/x/dagRuns -d '{}'", "curl -XDELETE https://h/x",
    "curl --json '{}' https://h/api/jobs/run-now", "curl https://h/api/jobs -d @body.json",
    "curl https://ch:8123/?query= --data 'DROP TABLE t'",
    # Posting
    "gh issue create -t x", "gh pr comment 3 -b hi", "gh api repos/o/r/issues -f title=x",
    "gh api graphql -f query='mutation { x }'", "curl -X POST https://slack.com/api/chat.postMessage -d x",
    # Text notes followed by a real write
    "cat >> rca-x-evidence.md <<'EOF'\nnote\nEOF\nsqlite3 x.db 'DROP TABLE t'",
]

PASS_SHELL = [
    'sqlite3 x.db "SELECT * FROM t"', "sqlite3 x.db '.schema t'", "ls", "cat build.sql",
    'git grep -n "INSERT INTO fct"', "grep -r 'DROP TABLE' models", "grep -rn 'dbt run' dags/",
    "rg 'airflow dags trigger' . | head", "git log --oneline -- update.sql", "git log -p -G'delete from t' -- models/",
    'echo "Proposed: DELETE FROM t" >> rca-x-evidence.md', "echo 'run `dbt run` later' >> rca-x-evidence.md",
    "printf 'DROP TABLE t' >> rca-x-evidence.md", "date -u; sqlite3 x.db 'SELECT 1'",
    "cat >> rca-x-evidence.md <<'EOF'\n```sql\nDELETE FROM t;\n```\nran sqlite3, then `dbt run`\nEOF",
    "cat <<'EOF' >> a.md\nDELETE FROM t;\nEOF\nsqlite3 x.db 'SELECT 1'",
    "psql -c \"SELECT * FROM h WHERE query_text ILIKE '%insert into fct_purchases%'\"",
    "bq show ds.t", "bq query 'SELECT 1'", "bq ls", "dbt source freshness", "dbt ls", "dbt compile -s x",
    "gh run list", "gh run view 1 --log-failed", "gh issue list", "gh search code 'INSERT INTO fct'",
    "gh pr view 3 --comments", "gh api repos/o/r/commits", "gh api graphql -f query='query { x }'",
    "airflow dags list-runs -d x", "airflow tasks states-for-dag-run x y", "aws glue get-job-runs --job-name x",
    "aws s3 ls s3://b", "aws s3 cp s3://b/k .", "aws logs start-query --query-string 'fields @message'",
    "aws athena start-query-execution --query-string 'SELECT 1'", "databricks jobs list-runs --job-id 1",
    "dagster run list", "prefect flow-run ls", "curl -s https://h/api/v1/dags/x/dagRuns",
    "curl -X POST https://h/rest/api/3/search -d '{\"jql\":\"x\"}'", "python3 -m unittest discover tests",
    "kubectl logs pod", "kubectl get jobs", "find . -name '*.sql'",
]

ASK_SQL = [
    "INSERT INTO t VALUES (1)", "insert overwrite table t select 1", "INSERT ds.t (a) VALUES (1)",
    "UPDATE t SET a = 1", "UPDATE t AS x\nSET a = 1 WHERE b = 2", "UPDATE a JOIN b ON a.i = b.i SET a.x = 1",
    'UPDATE "my table" SET a = 1', "UPDATE ONLY t SET (a, b) = (1, 2)", "UPDATE t SET a.b = 1",
    "DELETE FROM t", "DELETE ds.t WHERE true", "DELETE t", "DELETE t;",
    "MERGE INTO t USING s ON t.id = s.id WHEN MATCHED THEN DELETE", "MERGE ds.t x USING s ON 1=1",
    "DROP TABLE t", "drop materialized view v", "TRUNCATE TABLE t", "TRUNCATE t", "ALTER TABLE t ADD c INT",
    "CREATE OR REPLACE TABLE t AS SELECT 1", "CREATE TEMP TABLE t (a INT)", "SELECT * INTO t2 FROM t",
    "GRANT SELECT ON t TO u", "COPY INTO t FROM @s", "COPY t FROM '/tmp/x'", "CALL cleanup()", "EXEC sp_x 1",
    "EXECUTE IMMEDIATE 'x'", "SELECT 1; DELETE FROM t", "WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d",
    "EXPLAIN ANALYZE DELETE FROM t", "DELETE /* x */ FROM t", "SELECT '--', 1; DELETE FROM t",
    "DELETE\\nFROM t", "DELETE -- x\nFROM t", "VACUUM", "VACUUM FULL t", "vacuum t retain 0 hours",
    "REFRESH MATERIALIZED VIEW v", "OPTIMIZE t ZORDER BY (a)", "OPTIMIZE TABLE t FINAL", "MSCK REPAIR TABLE t",
    "REMOVE @stage/path", "SELECT 1 WHERE a LIKE 'x'; DROP TABLE t",
]

PASS_SQL = [
    "SELECT * FROM t WHERE event_date = '2025-01-01'", "SELECT updated_at, deleted, is_insert FROM t",
    "SELECT REPLACE(a, 'x', 'y'), TRUNCATE(b, 2), INSERT(c, 1, 2, 'z') FROM t", "SHOW CREATE TABLE t",
    "DESCRIBE TABLE t", "SHOW TABLES LIKE 'x'", "EXPLAIN SELECT 1", "WITH a AS (SELECT 1 AS x) SELECT x FROM a",
    "SELECT create_time, table_name FROM information_schema.tables", "SELECT COUNT(*) FROM t WHERE op = 'DELETE'",
    "SELECT date_trunc('day', ts) FROM t",
    "SELECT * FROM history WHERE query_text ILIKE '%insert into fct_purchases%' AND start_time > '2025-03-01'",
    "SELECT * FROM j WHERE REGEXP_CONTAINS(query, r'(?i)merge into fct')",
    "SELECT * FROM j WHERE CONTAINS(query_text, 'drop table fct')",
]

ASK_TOOLS = [
    ("mcp__dbt__run", {"selector": "x"}), ("mcp__dbt__build", {}), ("mcp__dbt__seed", {}),
    ("mcp__databricks__run_now", {"job_id": 1}), ("mcp__airflow__pause_dag", {"dag_id": "x"}),
    ("mcp__airflow__trigger_dag_run", {"dag_id": "x"}), ("mcp__x__launch_run", {}), ("mcp__x__startJob", {}),
    ("mcp__db__delete_rows", {"table": "t"}), ("mcp__db__dropTable", {"name": "t"}),
    ("mcp__db__write_query", {"query": "SELECT 1"}), ("mcp__slack__post_message", {"text": "hi"}),
    ("mcp__slack__slack_send_message", {"text": "hi"}), ("mcp__slack__conversations_add_message", {}),
    ("mcp__jira__create_issue", {}), ("mcp__jira__addCommentToJiraIssue", {}), ("mcp__jira__transitionJiraIssue", {}),
    ("mcp__github__add_comment", {}), ("mcp__github__pull_request_review_write", {}),
    ("mcp__db__get_data", {"sql": "DROP TABLE t"}), ("mcp__db__read_query", {"query": "DELETE FROM t"}),
    ("mcp__terminal__run_in_terminal", {"command": "dbt run"}),
]

PASS_TOOLS = [
    ("mcp__github__search_code", {"query": "INSERT INTO fct_purchases"}),
    ("mcp__github__search_code", {"q": "MERGE INTO fct"}), ("mcp__jira__searchJiraIssuesUsingJql", {"jql": 'text ~ "DROP TABLE"'}),
    ("mcp__slack__search_messages", {"query": "drop table orders"}), ("mcp__slack__search", {"query": "delete events"}),
    ("mcp__slack__find", {"text": "update the data set where x = 1"}),
    ("mcp__notes__open", {"text": "Please update everyone on the new data set: rows = 5"}),
    ("mcp__notes__open", {"text": "moved into production from staging"}), ("mcp__db__list_tables", {}),
    ("mcp__airflow__get_dag_runs", {"dag_id": "x"}), ("mcp__db__describe_table", {"table": "t"}),
    ("mcp__x__getJobRun", {}), ("mcp__db__run_query", {"query": "SELECT 1"}), ("mcp__db__execute_sql", {"sql": "SHOW TABLES"}),
    ("mcp__db__run", {"statement": "SELECT 1"}), ("mcp__athena__start_query_execution", {"query": "SELECT 1"}),
    ("mcp__analytics__run_report", {"metrics": ["users"]}), ("mcp__github__list_comments", {}),
    ("mcp__ccd_turn__update_plan", {"advance": True}), ("mcp__Claude_Browser__tabs_create", {}),
    ("mcp__ccd_session__start_session", {"title": "x"}), ("mcp__github__issue_read", {}),
]
