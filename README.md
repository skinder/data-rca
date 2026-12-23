# data-rca

A Claude Code plugin that investigates data issues and writes a root cause analysis (RCA) report.

How each analysis works:

1. Checks which data sources it can reach.
2. Describes every table before querying it: partitions, size, comments and field descriptions.
3. Confirms that the issue is real.
4. Searches Jira, GitHub, Slack, Teams or similar tools, where connected, for reports of the same or earlier issues.
5. Narrows it down: when it started, suddenly or gradually, and in which region, device type, app version or other segment.
6. Reads the ETL code to find the source tables, checks whether the issue was inherited or introduced in that ETL, and reviews recent commits.
7. Writes a report with the root cause, evidence and actions.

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

Use a **read-only** database account. The skill tells Claude to run only read queries and ask before changing data, but that is guidance, not a technical control.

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
| `skills/data-rca/references/table-description.md` | What to collect about each table, by platform |
| `skills/data-rca/references/known-issues.md` | Searching tickets and messages for similar issues |
| `skills/data-rca/references/etl-trace.md` | Source tables, inherited or introduced, and commit checks |
| `skills/data-rca/references/drill-down.md` | Method for narrowing to a segment and date |
| `skills/data-rca/references/sql-checks.md` | SQL checks |

After a change, increase `version` in `.claude-plugin/plugin.json` so that users receive the update.

## License

[MIT](LICENSE)
