# Stale or missing data: check the job runs

Use when a table stopped updating, or a day or batch is absent. Do not start with dimensions. Start where the data stopped moving.

**Look only.** Do not trigger, retry, clear, resume or mark a run without the user's approval. A rerun can duplicate data and overwrite the evidence.

## 1. Confirm that it is late

Compare the last load with the expected schedule, including its time zone, weekends and holidays. Use both:

- the newest partition or load timestamp in the data
- the table's last modified time in metadata

Metadata newer than the data means the job runs but brings nothing new. Also check that the user is looking at the live table, not an old copy, cached extract or disconnected dashboard.

## 2. Find the first stale layer

Get the source tables from the ETL code ([etl-trace.md](etl-trace.md), sections 1 and 2), then compare the newest data in each:

```sql
SELECT 'raw' AS layer, MAX(event_date) AS newest_date, MAX(loaded_at) AS last_loaded_at
FROM source_table WHERE event_date >= '2025-03-03'
UNION ALL
SELECT 'target', MAX(event_date), MAX(loaded_at)
FROM target_table WHERE event_date >= '2025-03-03';
```

The fault is in the job that writes the **first stale layer**, or before it if the source itself is stale. Everything after it is only waiting.

## 3. Read the runs of that job

Collect the last 10 or so runs, covering at least one good run: scheduled time, actual start and end, state, attempts, rows read and written, code version, error.

| What you see | Meaning | Check next |
|---|---|---|
| No run at all | Not scheduled | Paused, schedule changed, scheduler down, expired trigger |
| Queued or waiting | Blocked | Worker capacity, concurrency limit, sensor or dependency |
| Upstream failed or skipped | Not the cause | Go to that upstream job |
| Failed | Error in this job | Its log |
| Running much longer than usual | Stuck or slow | Locks, data growth, hanging connection |
| Success with zero rows | **Silent failure** | Watermark, filter, empty source, wrong path |
| Success with normal rows, data absent | Wrong target or not committed | Environment, schema, later overwrite |
| Several attempts, then success | Possible duplicate load | Check 3 in [sql-checks.md](sql-checks.md) |

## 4. Where to find runs and logs

Prefer the orchestrator's connector or UI. Commands vary by version, so check the built-in help.

| System | Runs | Logs and detail |
|---|---|---|
| Airflow | `airflow dags list-runs`, `airflow tasks states-for-dag-run`, or the REST API | Task instance log for each attempt |
| dbt | `target/run_results.json`, dbt Cloud run history | `logs/dbt.log`; `dbt source freshness` results |
| Dagster, Prefect | Run history, schedule and sensor ticks | Step or task logs |
| Databricks | `databricks jobs list-runs` | Run output, cluster events |
| Snowflake | `INFORMATION_SCHEMA.TASK_HISTORY()`, `COPY_HISTORY()` | `ERROR_MESSAGE` column |
| BigQuery | `INFORMATION_SCHEMA.JOBS`, scheduled query run history | `error_result` column |
| GitHub Actions | `gh run list` | `gh run view <id> --log-failed` |
| Cron or scripts | Scheduler configuration, system log | The script's own log file |

Some teams keep a job run or audit table in the warehouse. Look for one when describing the tables.

**Reading a log:** find the **first** error of the **first** failed run. Later errors are often consequences, and later runs may fail for another reason. Compare with the last good run: what differs in version, parameters, row counts and duration? Logs can contain credentials and personal data, so quote only the lines needed and mask the rest.

## 5. When the job succeeds but loads nothing

Compare the stored watermark with the source:

```sql
SELECT COUNT(*) AS rows_waiting, MIN(event_date) AS oldest, MAX(event_date) AS newest
FROM source_table
WHERE event_date >= '2025-03-03'
  AND loaded_at > '2025-03-10 02:00:00';  -- the watermark the job used
```

- **Rows waiting:** the job's filter or target is wrong.
- **None waiting, although the source has newer event dates:** the watermark is too far ahead, often because of one future-dated record or a time zone difference.
- **The source is empty:** move up a layer.

## 6. Establish the cause and proof

"The job failed" is a symptom. Continue to why it failed, what changed since the last good run (section 4 of [etl-trace.md](etl-trace.md)), and why nobody was alerted.

**Proof:** the first missed or empty run matches the moment the data stopped, and the cause explains that run and every later one.

For the repair, propose the exact runs to repeat, in order, and say whether the job can safely be rerun without creating duplicates.

**Repairing a watermark** that a bad record pushed too far takes three things: correct the bad value where the job reads it, reset the watermark (if it is calculated from the target, correct or remove the bad record there too), and confirm that the bad record itself will be loaded. Its corrected value is often older than the restored watermark, so the next run skips it. In that case correct it directly in the target, or load it separately.
