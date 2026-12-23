# Data RCA: <short description of the issue>

| | |
|---|---|
| **Status** | Investigating / Root cause found / Fixed / Closed |
| **Issue type** | Changed over time / Two systems disagree / Stale or missing data / Faulty records |
| **Severity** | High / Medium / Low |
| **Confidence in root cause** | Confirmed / Probable / Unknown |
| **Author** | |
| **Report date** | YYYY-MM-DD |
| **Affected data** | Tables, columns, reports |
| **Affected records** | For example: Android, app version 5.2.0. Or: the 12 March load. Or: global |
| **Origin** | Introduced in <ETL step, job run or report> / Inherited from <source table> / Source change not handled by <ETL step> |
| **Repeat issue** | Not checked: <no tracker or messenger connected> / None found in <places searched> / Yes: <link to earlier issue> |
| **Onset** | Sudden / Gradual / Spike / Recurring |
| **Evidence log** | <file name> |
| **Affected period** | YYYY-MM-DD to YYYY-MM-DD, or ongoing |

> Severity guide. **High:** wrong external, financial or regulatory figures, or a wrong decision already made. **Medium:** wrong internal reporting. **Low:** limited effect, or caught before use.

> Cite evidence log entries as E1, E2 and so on next to each number or claim.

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

## 4. Narrowing down

Keep the part that fits the issue type and remove the others. Combine them if more than one was used.

### Changed over time, or faulty records

**Baseline:** <dates>  **Normal range:** <lowest to highest of earlier weeks>  **Bad period:** <dates>  **Metric:** <definition>

**Path:** <All (-18%) → Android (-41%) → app version 5.2.0 (-97%)>

| Dimension | Segment | Baseline | Bad period | Change % | Share of total change | Finding |
|---|---|---|---|---|---|---|
| | | | | | | Source / Correlated / Not involved |

- **Onset:** <sudden or gradual, first bad date and hour, inside the segment>
- **Without the segment:** <metric returns to baseline, or remaining difference>

### Two systems disagree

| | Side A: <name> | Side B: <name> |
|---|---|---|
| Definition, filters and date used | | |
| Time zone, currency and data as of | | |

| Bridge | Amount | Error or definition difference | Evidence |
|---|---|---|---|
| Side A | | | |
| <cause> | | | |
| Unexplained | | | |
| Side B | | | |

### Stale or missing data

- **First stale layer:** <table, and newest data in each layer>

| Job run | Scheduled | State and attempts | Rows written | Note |
|---|---|---|---|---|
| Last good run | | | | |
| First bad run | | | | |

## 5. Timeline

State the time zone used: <time zone>

| Date and time | Event | Source |
|---|---|---|
| | Last known correct data | |
| | Issue introduced | |
| | Issue detected | |
| | Issue contained (only if done) | |
| | Issue fixed (only if done) | |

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

| # | Hypothesis | Check | Result | Evidence | Verdict |
|---|---|---|---|---|---|
| 1 | | | | E | Confirmed / Rejected / Open |

## 9. Root cause

<The mechanism: what happened, why it produced this error, and why it started when it did.>

- **Contributing factors:** <conditions that made it possible or worse>
- **Why it was not caught earlier:** <missing or ineffective check>
- **Unexplained remainder:** <amount, or none>

## 10. Resolution

Everything here is a proposal unless it is marked Done. Use Done only with a date and evidence.

| Step | Description | Status |
|---|---|---|
| **Contain** | <how to stop further damage> | Proposed / Approved / Done on YYYY-MM-DD |
| **Fix** | <change to the cause> | Proposed |
| **Repair data** | <exact steps in order, backfill range and rollback> | Proposed |
| **Repair test** | <result of the SELECT statements: rows removed, changed and loaded, the expected row count of the table, and valid source records still missing, which should be 0 (E...)> | Tested on paper |
| **Verify** | <query, its result now, and the expected result after the repair (E...)> | Proposed |

## 11. Actions

| Action | Type | Owner | Due | Status |
|---|---|---|---|---|
| | Fix / Repair / Prevent / Detect | TBD | TBD | Proposed / Approved / Done |

## 12. Open questions

- <What is still unknown, and who or what can answer it>

## Appendix A: data sources and tables

| Table | System | Partition | Grain and key | Relevant field descriptions and caveats |
|---|---|---|---|---|
| | | | | |

**Sources not accessible:** <system, and what could not be checked>

## Appendix B: evidence

See the evidence log: <file name>. If the report will be shared without it, copy in the cited entries. Remove personal data and credentials.
