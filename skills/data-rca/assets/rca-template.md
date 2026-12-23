# Data RCA: <short description of the issue>

| | |
|---|---|
| **Status** | Investigating / Root cause found / Fixed / Closed |
| **Severity** | High / Medium / Low |
| **Confidence in root cause** | Confirmed / Probable / Unknown |
| **Author** | |
| **Report date** | YYYY-MM-DD |
| **Affected data** | Tables, columns, reports |
| **Source segment** | For example: Android, app version 5.2.0. Or: global |
| **Origin** | Introduced in <ETL step> / Inherited from <source table> / Source change not handled by <ETL step> |
| **Repeat issue** | No / Yes: <link to earlier issue> |
| **Onset** | Sudden / Gradual / Spike / Recurring |
| **Affected period** | YYYY-MM-DD to YYYY-MM-DD, or ongoing |

> Severity guide. **High:** wrong external, financial or regulatory figures, or a wrong decision already made. **Medium:** wrong internal reporting. **Low:** limited effect, or caught before use.

## 1. Summary

<Three or four sentences a non-technical reader can follow: what was wrong, why, the impact, and the current state.>

## 2. Issue

- **Expected:** <value and trusted source>
- **Actual:** <value and location>
- **Difference:** <absolute and %>
- **How it was detected:** <test, alert or person>

## 3. Impact

- **Rows affected:** <count and % of total>
- **Downstream tables and reports:** <list>
- **Business effect:** <decisions, customers, money>

## 4. Drill-down

**Baseline:** <dates>  **Bad period:** <dates>  **Metric:** <definition>

**Path:** <All (-18%) → Android (-41%) → app version 5.2.0 (-97%)>

| Dimension | Segment | Baseline | Bad period | Change % | Share of total change | Finding |
|---|---|---|---|---|---|---|
| | | | | | | Source / Correlated / Not involved |

- **Onset:** <sudden or gradual, first bad date and hour, inside the segment>
- **Without the segment:** <metric returns to baseline, or remaining difference>

## 5. Timeline

State the time zone used: <time zone>

| Date and time | Event | Source |
|---|---|---|
| | Last known correct data | |
| | Issue introduced | |
| | Issue detected | |
| | Issue contained | |
| | Issue fixed | |

## 6. Similar issues

| Date | Where | Summary | Link | Relevance |
|---|---|---|---|---|
| | Jira / Slack / Teams / GitHub | | | Same issue / Past repeat / Related change |

**Searched:** <places, terms and date range>

## 7. ETL trace

**Path:** <report: inherited ← fct_table: inherited ← stg_table: INTRODUCED ← raw_table: correct>

| Table | Built by | Source tables | Expected | Actual | Verdict |
|---|---|---|---|---|---|
| | <file or job> | | | | Correct / Inherited / Introduced |

**Commits reviewed**

| Commit | Deployed | File | Change | Could it cause this? |
|---|---|---|---|---|
| | | | | Yes, proven / No, because... |

## 8. Hypotheses tested

| # | Hypothesis | Check | Result | Verdict |
|---|---|---|---|---|
| 1 | | | | Confirmed / Rejected / Open |

## 9. Root cause

<The mechanism: what happened, why it produced this error, and why it started when it did.>

- **Contributing factors:** <conditions that made it possible or worse>
- **Why it was not caught earlier:** <missing or ineffective check>
- **Unexplained remainder:** <amount, or none>

## 10. Resolution

- **Containment:** <what was done to stop further damage>
- **Fix:** <change and link>
- **Data repair:** <backfill range, rerun order and rollback>
- **Verification:** <query, expected result and actual result>

## 11. Actions

| Action | Type | Owner | Due | Status |
|---|---|---|---|---|
| | Fix / Repair / Prevent / Detect | TBD | TBD | Open |

## 12. Open questions

- <What is still unknown, and who or what can answer it>

## Appendix A: data sources and tables

| Table | System | Partition | Grain and key | Relevant field descriptions and caveats |
|---|---|---|---|---|
| | | | | |

**Sources not accessible:** <system, and what could not be checked>

## Appendix B: evidence

<Queries with their results and run time, log excerpts and commit links. Remove personal data and credentials.>
