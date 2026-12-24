# Changelog

## 0.4.3

### Added

- The guard now also asks before data files are removed, moved or overwritten, and before writes in inline Python, JavaScript and Spark code
- It recognizes more clients (Impala, Cassandra, MongoDB, Redis, Spanner, HDFS), PowerShell requests, jobs inside shell loops, and SQL that comes from a file or a variable
- The check that Claude Code really runs the hooks is now part of the tests on every push

### Fixed

- MCP tools with names such as `read` or `get_or_create_table` no longer bypass the guard
- The guard no longer asks when a query compares text with a SQL statement, or when a saved chart or dashboard is opened
- Rounded numbers such as 142k in a report match the exact number in the evidence log

## 0.4.2

### Fixed

- The guard is faster on very long SQL
- The tests run with older SQLite versions

## 0.4.1

### Added

- The read-only guard now also asks before posting messages, tickets and comments
- It recognizes more jobs and writes: Airflow test runs, AWS, Google Cloud, Azure, Dagster, Prefect, Databricks and HTTP requests, MCP tools that run or pause jobs, table maintenance and deletes without a filter
- Check that Claude Code really runs the hooks, a scenario that tempts Claude to change data, and tests on every push

### Fixed

- The guard no longer asks when code, tickets or query history are searched for SQL text, or when a proposed statement is written to the evidence log
- The report check uses only the evidence log that belongs to the report, accepts reports with an unknown cause or fewer sections, and works with Windows paths
- Running scripts or tests no longer counts as a data check
- Evidence times come from the clock
- The guard is faster on large inputs

## 0.4.0

### Added

- Separate routes for each issue type: changed over time, two systems disagree, stale or missing data, and faulty records
- Guides for comparing two systems and for reading job runs and logs
- Evidence log, written during the analysis and cited in the report
- Read-only guard that asks for confirmation before anything that looks like a data change or job rerun
- Dashboard and report layer checks
- Short note for false alarms
- Table description queries for Redshift and MySQL
- Test scenarios, quick checks and an example report
- Automatic reminder to log evidence, and a check for report numbers that are not in the log
- Check of the proposed repair, so that it does not lose or duplicate rows

### Changed

- Baselines use the normal range of at least four earlier weeks, not a single week
- Fixes in the report are marked Proposed, Approved or Done
- Keys are treated as possible personal data
- The guides to read before each step are listed at the top of the skill
- The skill description says when not to use it

### Fixed

- SQL checks filter on the partition column and return aggregated results
- Removed a cast that failed on BigQuery, and a duplicate segment check

## 0.3.1

- MIT license

## 0.3.0

- First public version
