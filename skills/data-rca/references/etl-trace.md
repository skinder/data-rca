# Trace the issue through the ETL code

Goal: name the exact step that introduced the issue, or show that it was inherited from a source table.

## First: the report layer

If the issue was seen in a dashboard or report, compare its number with a direct query on the table it reads, using the same filters. If the table is right and the report is wrong, the fault is here and the ETL is not involved. Check:

- **Filters:** default, hidden, relative-date and per-user filters, and filters on a whole page or a single chart
- **Calculated fields:** formulas, averages of averages, null handling, distinct counts added across groups
- **Joins or blends** inside the tool, which can multiply or drop rows
- **Data freshness:** extract or import schedule, cache, last refresh error
- **Connection:** the right table, environment and custom SQL
- **Access rules:** row-level security, so two people see different totals
- **Display:** time zone, currency, rounding, top-N limits, partial periods

Export or read the SQL the tool generates when possible, instead of guessing from the chart. Check the version history for recent edits.

## 1. Find the code that builds the table

Search the repository for the table name, then keep the files that **write** to it:

```bash
git grep -n -i "fct_purchases"
```

Look for `INSERT INTO`, `MERGE INTO`, `CREATE TABLE AS`, `CREATE VIEW`, `COPY INTO`, `saveAsTable`, `.write` and `to_sql`. Also check:

- **dbt:** the model file has the table's name, unless `alias` is set. Its sources are the `ref()` and `source()` calls.
- **Orchestrators (Airflow, Dagster and others):** job definitions, parameters and schedules. Table names may be built from variables.
- **No repository match:** view definition, stored procedure, warehouse query history, or a low-code tool. Search for the name without its schema or environment prefix.

A table can have more than one writer, such as a daily job and a backfill script. Find them all. Confirm which branch and version is really deployed.

If there is no local copy of the repository, use the version control connector or `gh search code`.

## 2. List the source tables

From the code, list everything the step reads (`FROM`, `JOIN`, `ref()`, `source()`, file paths, APIs) and record it:

| Target | Built by | Source tables | Filters, joins and logic affecting the bad column |
|---|---|---|---|

Trace the bad **column** back through its expressions, so you follow only the sources that feed it. For missing or duplicated rows, follow every join and filter as well. If a lineage tool or metadata exists, use it to cross-check the code.

## 3. Inherited or introduced?

Describe each source table first. Then compare source and target for the affected segment, on a good day and a bad day.

Make the comparison fair: apply the step's own filters, joins and time zone, and use the same grain. For a transformed column, recompute the expected value from the source independently, rather than running the step's own suspect expression.

| Source on the bad day | Target on the bad day | Verdict | Next |
|---|---|---|---|
| Wrong | Wrong by the same amount | **Inherited** | Move up: the source becomes the target. Repeat from section 1 |
| Correct | Wrong | **Introduced here** | Find the faulty line and the change behind it |
| Wrong | Wrong by a different amount | **Both** | Trace each part separately |
| Changed format or meaning, but valid | Wrong | **Broken contract** | The source changed and this step did not handle it. Report both sides |
| Correct | Correct | **Later or temporary** | Check the report layer, caching, or whether the data was reloaded since |

A source may have been corrected after the ETL ran, so it can look right today although it was wrong at load time. Compare load times, and use table history or time travel if available.

Stop moving up at the first step that introduces the issue, or at the system where the data is created. If you lose access on the way, name the last table checked, the next one to check and who might own it.

Record the full path:

`report: inherited ← fct_purchases: inherited ← stg_purchases: INTRODUCED ← raw_purchases: correct`

## 4. Check recent commits

Do this for the code of **every step on the path**, not only the final table. Include shared macros, configuration, schema files, dependencies and job schedules.

Start about two weeks before the first bad date. A change can stay hidden until a certain input arrives, so go further back if nothing fits.

```bash
git log --since="2025-02-24" --until="2025-03-17" --date=iso --format="%h %cd %an %s" -- models/stg_purchases.sql
```

```bash
git log -p -G"amount_text" -- models/
```

The first lists changes to a file; the second finds commits where any changed line mentions a term, such as the bad column. (`-S` would miss edits that keep the term but change the logic around it.) Add `--follow` for a single renamed file. Run `git fetch` first if the copy may be outdated.

For each candidate, read the diff, not only the message, and answer:

1. **Does it touch** the bad column, or the filter, join or grain that affects it?
2. **Would it produce** this exact error, in this segment?
3. **When was it deployed?** Commit, merge and deploy times differ. Compare the first run after deployment with the first bad load.

Then read its pull request and linked ticket for the intent and review discussion. Also check for changes **outside** this repository: app releases, source schema changes and configuration.

Confirm by comparison: run the old and new logic as SELECT statements on the same bad-day input. If the old logic gives the right value and the new one does not, the commit is proven. If both are wrong, the input changed, not the code.

If no commit fits, say so. That points to the source data, infrastructure or a manual change.

In the report, link the commit and describe the change. Do not blame its author.
