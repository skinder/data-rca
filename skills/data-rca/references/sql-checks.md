# SQL checks

Read-only patterns in mostly standard SQL. Replace `source_table`, `target_table`, `id`, `amount` and similar names, and adapt date functions to the dialect.

**`event_date` stands for the partition column.** Every query keeps a filter on it. Change the dates to the window you need, and do not remove the filter on a large table. Results are aggregated; individual keys are shown only where stated.

## 1. Volume and freshness by day

Finds the first bad date, gaps and stale tables. Days with no rows do not appear, so look for missing dates or join to a calendar table.

```sql
SELECT event_date,
       COUNT(*)       AS row_count,
       SUM(amount)    AS total_amount,
       MAX(loaded_at) AS last_loaded_at
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
GROUP BY event_date
ORDER BY event_date;
```

## 2. Reconcile two layers

Aggregate each side before joining, so the comparison itself cannot fan out. If the dialect has no `FULL OUTER JOIN` (such as MySQL), combine two `LEFT JOIN` queries with `UNION`.

```sql
WITH s AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM source_table
  WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY event_date
), t AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM target_table
  WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY event_date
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

For floating-point amounts, compare with a tolerance instead of `<>`. To compare two independent systems, use [reconcile.md](reconcile.md).

## 3. Duplicate keys

```sql
WITH d AS (
  SELECT id, COUNT(*) AS copies,
         MIN(event_date) AS first_date, MAX(event_date) AS last_date,
         MIN(loaded_at) AS first_load, MAX(loaded_at) AS last_load
  FROM target_table
  WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY id
  HAVING COUNT(*) > 1
)
SELECT first_date, last_date, first_load, last_load,
       COUNT(*) AS duplicated_keys,
       SUM(copies - 1) AS extra_rows
FROM d
GROUP BY first_date, last_date, first_load, last_load
ORDER BY extra_rows DESC
LIMIT 50;
```

Different load times suggest a repeated load. Identical load times suggest join fan-out or duplicates in the source. The filter only finds copies inside the window: if a record can be loaded again under another date, widen it. Use `TOP 50` in SQL Server.

## 4. Missing keys

The target window is wider than the source window, so a record stored under a neighbouring date is not reported as missing. Swap the tables to find rows that exist only in the target.

```sql
SELECT s.event_date, COUNT(*) AS missing_rows
FROM source_table s
WHERE s.event_date BETWEEN '2025-03-03' AND '2025-03-16'
  AND NOT EXISTS (
    SELECT 1 FROM target_table t
    WHERE t.id = s.id
      AND t.event_date BETWEEN '2025-02-28' AND '2025-03-19'
  )
GROUP BY s.event_date
ORDER BY s.event_date;
```

## 5. Join fan-out

Any row returned means a join on this key multiplies rows. Lookup tables are usually small and unpartitioned. If this one is partitioned, such as a daily snapshot, filter it to the partition the ETL joins to.

```sql
SELECT join_key, COUNT(*) AS matches
FROM lookup_table
GROUP BY join_key
HAVING COUNT(*) > 1
ORDER BY matches DESC
LIMIT 50;
```

## 6. Unmatched lookups

Rows an inner join would drop, or a left join would leave null.

```sql
SELECT t.join_key, COUNT(*) AS unmatched_rows
FROM target_table t
LEFT JOIN lookup_table l ON l.join_key = t.join_key
WHERE t.event_date BETWEEN '2025-03-03' AND '2025-03-16'
  AND l.join_key IS NULL
GROUP BY t.join_key
ORDER BY unmatched_rows DESC
LIMIT 50;
```

If the join key in check 5 or 6 identifies a person, return only the counts.

## 7. Null rate by day

```sql
SELECT event_date,
       COUNT(*) AS row_count,
       100.0 * SUM(CASE WHEN amount IS NULL THEN 1 ELSE 0 END) / COUNT(*) AS null_pct
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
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
       SUM(CASE WHEN amount = 0 THEN 1 ELSE 0 END) AS zero_rows
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
GROUP BY event_date
ORDER BY event_date;
```

To see which segment carries a shift, use [drill-down.md](drill-down.md).

## 9. Value differences on matching keys

Run only when the key is unique on both sides (check 3). It counts the differences and shows their pattern, without listing records.

```sql
SELECT s.event_date,
       CASE WHEN t.amount IS NULL THEN 'null in target'
            WHEN s.amount IS NULL THEN 'null in source'
            WHEN t.amount = 0 THEN 'zero in target'
            WHEN t.amount > s.amount THEN 'target higher'
            ELSE 'target lower' END AS difference_type,
       COUNT(*) AS row_count,
       SUM(COALESCE(t.amount, 0) - COALESCE(s.amount, 0)) AS total_difference,
       MIN(1.0 * t.amount / NULLIF(s.amount, 0)) AS min_ratio,
       MAX(1.0 * t.amount / NULLIF(s.amount, 0)) AS max_ratio
FROM source_table s
JOIN target_table t ON t.id = s.id
WHERE s.event_date BETWEEN '2025-03-03' AND '2025-03-16'
  AND t.event_date BETWEEN '2025-02-28' AND '2025-03-19'
  AND (s.amount <> t.amount
       OR (s.amount IS NULL AND t.amount IS NOT NULL)
       OR (s.amount IS NOT NULL AND t.amount IS NULL))
GROUP BY 1, 2
ORDER BY 1, 2;
```

An identical minimum and maximum ratio means one constant factor. If you need examples to look up in the source, select at most 10 surrogate keys from a single day.

## Dialect-specific metadata

- **Schema, partitions and comments:** see [table-description.md](table-description.md)
- **Query history:** Snowflake `ACCOUNT_USAGE.QUERY_HISTORY`; BigQuery `INFORMATION_SCHEMA.JOBS`; PostgreSQL `pg_stat_statements` if enabled
- **Earlier table state:** Snowflake and Delta Lake time travel; BigQuery `FOR SYSTEM_TIME AS OF`, within the retention period

Comparing the table before and after the suspected change is often the quickest proof.
