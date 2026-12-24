# data-rca

A Claude Code plugin that investigates data issues and writes a root cause analysis (RCA) report.

How each analysis works:

1. Checks which data sources it can reach.
2. Describes every table before querying it: partitions, size, comments and field descriptions.
3. Confirms that the issue is real. If it is a false alarm, it writes a short note explaining why, and stops.
4. Searches Jira, GitHub, Slack, Teams or similar tools, where connected, for reports of the same or earlier issues.
5. Narrows it down, depending on the type of issue:
   - **Changed over time:** compares with normal weeks by region, device type, app version and other segments
   - **Two systems disagree:** compares both sides by day, segment and key, and explains the gap step by step
   - **Stale or missing data:** finds the first table that stopped, then reads its job runs and logs
   - **Faulty records:** finds what duplicates, nulls or invalid values have in common
6. Checks the dashboard's own logic, reads the ETL code to find the source tables, checks whether the issue was inherited or introduced in that ETL, and reviews recent commits.
7. Writes a report with the root cause, evidence and proposed actions.

Review the proposed repair and its verification query before running them. In testing, these were the parts most likely to contain a mistake, even when the root cause was right.

Every check is saved to an evidence log as it happens, and the report refers to it. See an [example report](examples/rca-2025-03-24-android-revenue.md) and its [evidence log](examples/rca-2025-03-24-android-revenue-evidence.md).

## Install

```bash
claude plugin marketplace add skinder/data-rca
```

```bash
claude plugin install data-rca@skinder-plugins
```

## Connect your data sources

The plugin contains no connections or credentials. **Before the first analysis, connect Claude to every system involved**, usually through MCP servers:

- **Required:** the data warehouse or database that holds the affected tables, including permission to read table metadata
- **Recommended:** upstream source databases, event or product analytics, the orchestrator, version control such as GitHub, an issue tracker such as Jira, and a messenger such as Slack or Teams

Add a server with the command its provider documents, for example:

```bash
claude mcp add --transport http my-warehouse https://example.com/mcp
```

Then check the connections:

```bash
claude mcp list
```

Missing optional tools do not block an analysis. The report lists what could not be checked. Claude can only search channels and projects that your own connection can see, and is told not to post without approval.

## Read-only guard

Use a **read-only** database account. That is the only complete protection.

As a second layer, the plugin checks each shell command and MCP call once an analysis has started, and asks you to confirm anything that looks like it:

- **changes data**, such as `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `DROP`, `TRUNCATE` or `VACUUM`, or a data frame write in inline Python
- **changes data files**, such as removing or overwriting a SQLite, DuckDB or Parquet file outside the temporary folder
- **runs or changes a job**, such as `dbt run`, `airflow tasks test`, `aws glue start-job-run` or an MCP tool that triggers a run
- **posts something**, such as a message, ticket or comment

It starts when the skill is used and stays active for the rest of that session. If you clear the conversation or resume it later, it is off until the skill is used again.

- It can miss writes inside stored functions, script files, less common tools or SQL that is built while running.
- It sometimes asks about a harmless call. Searching code, tickets or query history for SQL text should not trigger it.
- It needs Python 3. Without it, every shell command and MCP call asks for confirmation.

A second check never blocks anything. It reminds Claude to keep the evidence log up to date, and lists numbers in the report that are not in the log. Rounded numbers such as 142k are compared with the exact ones.

## Use

Describe the problem, and Claude picks up the skill:

> Yesterday's revenue on the sales dashboard is 20% higher than in billing. Find out why.

Or call it directly:

```
/data-rca:data-rca orders table has had no new rows since Monday
```

At the start, Claude reports which sources it can reach and what it cannot check. Without database access, it gives you queries to run and works from the results.

## Customize

| File | Contents |
|---|---|
| `skills/data-rca/SKILL.md` | Investigation steps and rules |
| `skills/data-rca/assets/rca-template.md` | Report template |
| `skills/data-rca/assets/false-alarm-note.md` | Note for false alarms |
| `skills/data-rca/references/table-description.md` | What to collect about each table, by platform |
| `skills/data-rca/references/known-issues.md` | Searching tickets and messages for similar issues |
| `skills/data-rca/references/etl-trace.md` | Source tables, inherited or introduced, and commit checks |
| `skills/data-rca/references/drill-down.md` | Changed over time: narrowing to a segment and date |
| `skills/data-rca/references/reconcile.md` | Two systems disagree: explaining the gap |
| `skills/data-rca/references/job-runs.md` | Stale or missing data: job runs and logs |
| `skills/data-rca/references/sql-checks.md` | SQL checks |
| `hooks/sql_guard.py` | Read-only guard |
| `hooks/rca_checks.py` | Evidence log reminder and report check |

The [test scenarios](evals/README.md) show whether a change made the results better or worse. Start with the quick checks, which use no Claude usage:

```bash
python3 -m unittest discover tests
```

After a change, add it to [CHANGELOG.md](CHANGELOG.md) and increase `version` in `.claude-plugin/plugin.json` so that users receive the update.

## License

[MIT](LICENSE)
