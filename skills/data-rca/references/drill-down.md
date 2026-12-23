# Drill down to the source segment

Use when a metric **changed over time**, or when you can identify the faulty rows. If two systems disagree, use [reconcile.md](reconcile.md). If data stopped arriving, use [job-runs.md](job-runs.md).

Goal: the smallest segment that explains the issue, for example "Android, app version 5.2.0, from 10 March" rather than "revenue is down".

The SQL is mostly standard. `event_date` stands for the partition column. Replace the dates, names and metric.

## 1. Choose the baseline

Compare the bad period with a period known to be good, of equal length and with the same weekdays. Avoid holidays, launches and incidents. If periods differ in length, compare daily averages. Leave out the current, incomplete day.

**One earlier week is not enough to call something abnormal.** Check the normal range over at least four earlier weeks:

```sql
WITH daily AS (
  SELECT event_date, SUM(amount) AS metric
  FROM target_table
  WHERE event_date BETWEEN '2025-02-03' AND '2025-03-16'
  GROUP BY event_date
), compared AS (
  SELECT event_date, metric,
         LAG(metric, 7)  OVER (ORDER BY event_date) AS week_1,
         LAG(metric, 14) OVER (ORDER BY event_date) AS week_2,
         LAG(metric, 21) OVER (ORDER BY event_date) AS week_3,
         LAG(metric, 28) OVER (ORDER BY event_date) AS week_4
  FROM daily
)
SELECT event_date, metric, week_1, week_2, week_3, week_4,
       100.0 * metric / NULLIF((week_1 + week_2 + week_3 + week_4) / 4.0, 0) - 100 AS pct_vs_average
FROM compared
WHERE event_date >= '2025-03-03'
ORDER BY event_date;
```

This needs a row for every date; join to a calendar table if days are missing. Treat a day as abnormal when it is clearly outside the span of the earlier weeks, allowing for any growth trend. If it is inside, this may be normal variation: return to step 4 of the skill. Leave known bad weeks out of the range.

Apply the same test to a suspect segment. Small segments vary more, so a 30% change can be normal for them.

## 2. When did it start?

```sql
SELECT event_date, COUNT(*) AS row_count, SUM(amount) AS metric
FROM target_table
WHERE event_date BETWEEN '2025-02-01' AND '2025-03-15'
GROUP BY event_date
ORDER BY event_date;
```

Compare each day with its normal range from section 1, and classify the onset:

| Pattern | Typical causes | Look for |
|---|---|---|
| **Sudden step**, stays at new level | Release, configuration, schema or logic change | What changed that day. Then narrow to the hour |
| **Gradual** drift | App version rollout, growing backlog or duplicates, changing mix | Whether the drift follows adoption of a version or source |
| **Spike or dip**, then recovers | Failed or repeated load, outage | Job runs on that day |
| **Recurring** | Schedule, time zone, weekend or month-end logic | Hour or weekday pattern |

A gradual total can hide a sudden break in one segment: a faulty app version looks gradual because users update over several days. Repeat this check inside the suspect segment before settling on the onset.

For a sudden step, repeat by hour on the first bad day, in the time zone of the change log.

## 3. Which dimension carries it?

Test **every** relevant dimension found when describing the tables, not only the first suspect:

- **Geography:** region, country, market
- **Device:** device type, OS, OS version, model, browser
- **App:** app version, build, SDK version, release channel
- **Business:** product, channel, customer type, currency, payment method
- **Technical:** source system, load batch, job run, pipeline version, partition, event type

Run once per dimension. Combine several in one query with `GROUPING SETS` where supported, to scan the table once.

```sql
WITH seg AS (
  SELECT COALESCE(region, '(null)') AS segment,
         SUM(CASE WHEN event_date BETWEEN '2025-03-03' AND '2025-03-09' THEN amount ELSE 0 END) AS baseline,
         SUM(CASE WHEN event_date BETWEEN '2025-03-10' AND '2025-03-16' THEN amount ELSE 0 END) AS bad_period
  FROM target_table
  WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
  GROUP BY COALESCE(region, '(null)')
)
SELECT segment, baseline, bad_period,
       bad_period - baseline AS change,
       100.0 * (bad_period - baseline) / NULLIF(baseline, 0) AS change_pct,
       100.0 * (bad_period - baseline) / NULLIF(SUM(bad_period - baseline) OVER (), 0) AS share_of_change_pct
FROM seg
ORDER BY ABS(bad_period - baseline) DESC;
```

For a dimension that is not text, cast it first: `STRING` in BigQuery, Databricks and Spark, `CHAR` in MySQL, `VARCHAR` in most others.

Read both percentages together:

- **High share of change and a change_pct far from the other segments:** strong suspect.
- **High share, but the same change_pct as the others:** only a large segment. Not the source.
- **Large change_pct, tiny share:** noise or a separate, small issue.
- **All segments change by a similar percentage:** this dimension is not the cause. If that holds for every dimension, the fault is global: look at shared logic or the load.

If total change is near zero because segments offset each other, use the absolute change and ignore the share. Keep null and unknown segments: a rise there often means broken tracking or a failed lookup.

A **new** segment, such as a new app version, has no baseline. Users moving to it also make older versions fall. Compare a normalized metric, such as amount per user or events per session, with other versions in the same period.

## 4. Rates and averages

For conversion, average value or error rate, compute the numerator and denominator separately. Never sum or average segment rates. Then separate:

- **Rate effect:** the rate changed inside a segment. This points to a real fault.
- **Mix effect:** rates are stable, but the share of segments changed. This is often a real shift, not a data fault.

```sql
SELECT region,
       CASE WHEN event_date < '2025-03-10' THEN 'baseline' ELSE 'bad' END AS period,
       SUM(converted) AS numerator,
       COUNT(*) AS denominator,
       1.0 * SUM(converted) / NULLIF(COUNT(*), 0) AS rate
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
GROUP BY region, CASE WHEN event_date < '2025-03-10' THEN 'baseline' ELSE 'bad' END
ORDER BY region, period;
```

`COUNT(DISTINCT ...)` cannot be added across segments. Use it within a segment only.

## 5. Go deeper

Take the strongest segment, filter to it and repeat section 3 over the remaining dimensions. Record the path:

`All (-18%) → Android (-41%) → app version 5.2.0 (-97%) → uniform across regions: stop`

Stop when the change is **uniform** across every remaining dimension, or when groups are too small to be meaningful. Then narrow inside the segment: which event type, field, load batch or hour.

If two dimensions both look responsible, they may overlap, for example a region where most users have the faulty version. Cross them:

```sql
SELECT region, app_version,
       COUNT(*) AS row_count,
       SUM(amount) AS metric,
       1.0 * SUM(amount) / NULLIF(COUNT(*), 0) AS metric_per_row
FROM target_table
WHERE event_date BETWEEN '2025-03-10' AND '2025-03-16'
GROUP BY region, app_version
ORDER BY region, app_version;
```

If version 5.2.0 is bad in every region and other versions are fine in every region, version is the cause and region is only correlated.

## 6. Prove the segment

Both must hold:

1. **Without the segment, the issue disappears.** The rest matches its baseline.
2. **Inside the segment, the issue is clear,** and its onset matches the suspected change.

```sql
SELECT CASE WHEN app_version = '5.2.0' THEN 'suspect' ELSE 'rest' END AS part,
       event_date, COUNT(*) AS row_count, SUM(amount) AS metric,
       1.0 * SUM(amount) / NULLIF(COUNT(*), 0) AS metric_per_row
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
GROUP BY CASE WHEN app_version = '5.2.0' THEN 'suspect' ELSE 'rest' END, event_date
ORDER BY part, event_date;
```

**If users move between segments, as with a new app version, judge the rest by the normalized metric, not its total.** The rest shrinks because users left it, so its total falls even when it is healthy. As a check on the total, multiply the suspect segment's rows by the healthy metric per row: that estimated loss should be close to the overall gap.

If the row count itself is the problem, `metric_per_row` cannot show it. Normalize by something the fault does not affect, such as active users or sessions, ideally from another source.

If the rest still shows the issue on the right measure, there is a second cause or the segment is wrong. Continue drilling and state how much is explained so far.

## Identifiable faulty rows

When a rule marks a row as faulty (duplicate key, null, invalid value), no time baseline is needed. Compare the **share of faulty rows** in each segment, and repeat for every dimension, starting with load batch, load time and source:

```sql
SELECT load_batch,
       COUNT(*) AS row_count,
       SUM(CASE WHEN amount IS NULL THEN 1 ELSE 0 END) AS faulty_rows,
       100.0 * SUM(CASE WHEN amount IS NULL THEN 1 ELSE 0 END) / COUNT(*) AS faulty_pct
FROM target_table
WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16'
GROUP BY load_batch
ORDER BY faulty_pct DESC;
```

Replace the condition with your rule. For duplicates, mark every copy after the first using `ROW_NUMBER()` in a subquery that covers the wider window described in check 3 of [sql-checks.md](sql-checks.md).

Look for a segment near 100% with the others near 0%. Then go deeper as in section 5.

**Proof:** the rule finds no faulty rows outside the segment, and the first faulty row matches the suspected change or run.

## After the segment is found

The segment says **where** the problem is, not **why**. Continue with the upstream trace, limited to this segment.
