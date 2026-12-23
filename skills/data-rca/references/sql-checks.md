# SQL checks

Read-only patterns in mostly standard SQL. Replace `source_table`, `target_table`, `id`, `amount`, `event_date` and similar names, and adapt date functions to the dialect. Add a date or partition filter on large tables.

## 1. Volume and freshness by day

Finds the first bad date, gaps and stale tables. Days with no rows do not appear, so look for missing dates or join to a calendar table.

```sql
SELECT event_date,
       COUNT(*)       AS row_count,
       SUM(amount)    AS total_amount,
       MAX(loaded_at) AS last_loaded_at
FROM target_table
GROUP BY event_date
ORDER BY event_date;
```

## 2. Reconcile two layers

Aggregate each side before joining, so the comparison itself cannot fan out. If the dialect has no `FULL OUTER JOIN`, combine two `LEFT JOIN` queries with `UNION`.

```sql
WITH s AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM source_table GROUP BY event_date
), t AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM target_table GROUP BY event_date
)
SELECT COALESCE(s.event_date, t.event_date) AS event_date,
       s.row_count AS source_rows,
       t.row_count AS target_rows,
       COALESCE(t.total, 0) - COALESCE(s.total, 0) AS difference
FROM s
FULL OUTER JOIN t ON s.event_date = t.event_date
WHERE COALESCE(s.row_count, 0) <> COALESCE(t.row_count, 0)
   OR COALESCE(s.total, 0) <> COALESCE(t.total, 0)
ORDER BY 1;
```

For floating-point amounts, compare with a tolerance instead of `<>`.

## 3. Duplicate keys

```sql
SELECT id, COUNT(*) AS copies,
       MIN(loaded_at) AS first_load, MAX(loaded_at) AS last_load
FROM target_table
GROUP BY id
HAVING COUNT(*) > 1
ORDER BY copies DESC;
```

Different load times suggest a repeated load. Identical load times suggest join fan-out or duplicates in the source.

## 4. Missing keys

Swap the tables to find rows that exist only in the target.

```sql
SELECT s.event_date, COUNT(*) AS missing_rows
FROM source_table s
WHERE NOT EXISTS (SELECT 1 FROM target_table t WHERE t.id = s.id)
GROUP BY s.event_date
ORDER BY s.event_date;
```

## 5. Join fan-out

Any row returned means a join on this key multiplies rows.

```sql
SELECT join_key, COUNT(*) AS matches
FROM lookup_table
GROUP BY join_key
HAVING COUNT(*) > 1;
```

## 6. Unmatched lookups

Rows an inner join would drop, or a left join would leave null.

```sql
SELECT t.join_key, COUNT(*) AS unmatched_rows
FROM target_table t
LEFT JOIN lookup_table l ON l.join_key = t.join_key
WHERE l.join_key IS NULL
GROUP BY t.join_key
ORDER BY unmatched_rows DESC;
```

## 7. Null rate by day

```sql
SELECT event_date,
       COUNT(*) AS row_count,
       100.0 * SUM(CASE WHEN amount IS NULL THEN 1 ELSE 0 END) / COUNT(*) AS null_pct
FROM target_table
GROUP BY event_date
ORDER BY event_date;
```

## 8. Distribution shift

Reveals unit, currency and logic changes that leave the row count unchanged. A clean ratio such as 100 or 1000 between periods points to units.

```sql
SELECT event_date,
       MIN(amount) AS min_amount,
       AVG(amount) AS avg_amount,
       MAX(amount) AS max_amount,
       COUNT(DISTINCT amount) AS distinct_amounts
FROM target_table
GROUP BY event_date
ORDER BY event_date;
```

## 9. Concentration by segment

Compare a good and a bad date to see which segment carries the change.

```sql
SELECT segment,
       SUM(CASE WHEN event_date = '2025-01-01' THEN amount ELSE 0 END) AS good_day,
       SUM(CASE WHEN event_date = '2025-01-02' THEN amount ELSE 0 END) AS bad_day
FROM target_table
WHERE event_date IN ('2025-01-01', '2025-01-02')
GROUP BY segment
ORDER BY segment;
```

## 10. Value differences on matching keys

Run only when the key is unique on both sides (check 3).

```sql
SELECT s.id, s.amount AS source_amount, t.amount AS target_amount
FROM source_table s
JOIN target_table t ON t.id = s.id
WHERE s.amount <> t.amount
   OR (s.amount IS NULL AND t.amount IS NOT NULL)
   OR (s.amount IS NOT NULL AND t.amount IS NULL)
ORDER BY s.id;
```

## Dialect-specific metadata

- **Schema:** `information_schema.columns` in most databases, including PostgreSQL, Snowflake, BigQuery and SQL Server
- **Query history:** Snowflake `ACCOUNT_USAGE.QUERY_HISTORY`; BigQuery `INFORMATION_SCHEMA.JOBS`; PostgreSQL `pg_stat_statements` if enabled
- **Earlier table state:** Snowflake and Delta Lake time travel; BigQuery `FOR SYSTEM_TIME AS OF`, within the retention period

Comparing the table before and after the suspected change is often the quickest proof.
