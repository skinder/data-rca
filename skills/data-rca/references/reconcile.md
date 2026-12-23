# Two systems disagree

Use when two places show different numbers for the same thing, for example "the dashboard is 20% above billing". Compare side A with side B for the **same** period. A time baseline is not needed.

Do not assume either side is right. "Trusted" systems are wrong too.

## 1. Write down both definitions

Most mismatches are explained here. Fill this in from code, table comments and the dashboard's own settings, not from the metric's name:

| | Side A | Side B |
|---|---|---|
| Formula (gross or net, tax, refunds, discounts) | | |
| Filters and exclusions (tests, internal users, status) | | |
| Date used (ordered, paid, shipped, loaded) | | |
| Time zone and day boundary | | |
| Currency and conversion date | | |
| Grain and key | | |
| Data as of (last refresh) | | |

If side A or B is a dashboard, first check its report layer, as described in [etl-trace.md](etl-trace.md).

## 2. Look at the shape of the gap by day

Aggregate each side first, then join. Cover at least two weeks, including days that agree.

```sql
WITH a AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM side_a WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY event_date
), b AS (
  SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS total
  FROM side_b WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY event_date
)
SELECT COALESCE(a.event_date, b.event_date) AS event_date,
       a.row_count AS a_rows, b.row_count AS b_rows,
       a.total AS a_total, b.total AS b_total,
       COALESCE(a.total, 0) - COALESCE(b.total, 0) AS gap,
       1.0 * a.total / NULLIF(b.total, 0) AS ratio
FROM a FULL OUTER JOIN b ON a.event_date = b.event_date
ORDER BY 1;
```

| Shape | Usual cause |
|---|---|
| Constant ratio every day | Tax, currency, unit, or a systematic filter |
| Gap changes sign day to day, near zero over the period | Time zone, or a different date column |
| Only some days | Failed, repeated or late load on one side |
| Starts on one date | A change on one side: also use [drill-down.md](drill-down.md) |
| Only the latest days | Refresh delay |
| Rows match, totals do not | Amount logic, rounding or conversion |
| Rows do not match | Filters, duplicates, missing records or join fan-out |

## 3. Compare by segment

Repeat the query for one representative bad day or week, grouping by each dimension both sides share, such as region, product, status or payment method. Map differing codes and names first. Look for a segment where the ratio differs from the rest, or that exists on one side only.

## 4. Compare by key

Limit to the smallest period and segment that still shows the gap. Collapse each side to one row per key first, and count duplicates.

```sql
WITH a AS (
  SELECT id, COUNT(*) AS copies, SUM(amount) AS amount
  FROM side_a WHERE event_date BETWEEN '2025-03-10' AND '2025-03-10'
  GROUP BY id
), b AS (
  SELECT id, COUNT(*) AS copies, SUM(amount) AS amount
  FROM side_b WHERE event_date BETWEEN '2025-03-10' AND '2025-03-10'
  GROUP BY id
), matched AS (
  SELECT CASE WHEN b.id IS NULL THEN 'only in A'
              WHEN a.id IS NULL THEN 'only in B'
              WHEN a.copies <> b.copies THEN 'different number of copies'
              WHEN COALESCE(a.amount, 0) <> COALESCE(b.amount, 0) THEN 'different amount'
              ELSE 'match' END AS result,
         COALESCE(a.amount, 0) - COALESCE(b.amount, 0) AS gap
  FROM a FULL OUTER JOIN b ON a.id = b.id
)
SELECT result, COUNT(*) AS key_count, SUM(gap) AS gap
FROM matched
GROUP BY result
ORDER BY ABS(SUM(gap)) DESC;
```

The gaps in this result add up to the total gap. For the largest group, find what its rows have in common: status, source, batch, hour.

For "only in A" and "only in B", look for the same key on the other side **on neighbouring days**. If it is there, the two sides disagree on the date, not on the record.

**When the systems cannot be joined:** run the day and segment aggregates on each side separately and compare the results. For the key step, narrow to a small slice, then compare a limited list of surrogate or hashed keys. If there is no shared key, stop at the smallest matching slice and say so.

## 5. Build the bridge

Explain the gap from A to B, one cause at a time, with an amount proven by a query:

| Step | Amount |
|---|---|
| Side A | 120,000 |
| Refunds not deducted in A | -14,500 |
| Orders duplicated by the 10 March rerun in A | -5,400 |
| Unexplained | -100 |
| Side B | 100,000 |

Apply the causes in order, so overlapping rows are not counted twice. Aim for an unexplained remainder below 1% of the gap or the materiality the user gives, and always state it.

## 6. Decide

For each cause: is it a **legitimate definition difference** or an **error**? If only definitions differ, this is a false alarm: write the note described in step 4 of the skill. For errors, state which side is wrong and trace **that side** through its ETL.

**Proof:** applying the correction to the wrong side makes the two sides match, on the bad days and on a day not used to find the cause.
