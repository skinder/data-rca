# Evidence log: Android revenue drop

> Example with made-up data. The numbers come from the `app_version` [test scenario](../evals/README.md). Queries are shortened where marked.

**raw_purchases:** one row per purchase event received from the apps. Partitioned daily by `event_date` (UTC). Key `event_id`. `amount_text` holds the amount in EUR exactly as sent by the client. Dimensions: region, device_type, app_version.

**fct_purchases:** cleaned purchases, rebuilt daily by `etl/build_fct_purchases.sql`. Same partition, key and dimensions. `amount` is in EUR.

### E1 | step 4 | 2025-03-24 09:05 UTC | warehouse.db
Question: is the drop real, and outside normal variation?
Query: `SELECT MIN(event_date), COUNT(*), SUM(amount), AVG(amount) FROM fct_purchases WHERE event_date BETWEEN '2025-02-03' AND '2025-03-23' GROUP BY strftime('%W', event_date)`
Result:

| Week from | Purchases | Revenue | Average |
|---|---|---|---|
| 3 Feb | 10,207 | 253,385 | 24.82 |
| 10 Feb | 10,178 | 253,992 | 24.95 |
| 17 Feb | 10,225 | 255,481 | 24.99 |
| 24 Feb | 10,223 | 255,386 | 24.98 |
| 3 Mar | 10,220 | 255,787 | 25.03 |
| 10 Mar | 10,234 | 223,085 | 21.80 |
| 17 Mar | 10,202 | 190,539 | 18.68 |

Conclusion: confirmed. Revenue is far below its normal range of 253,385 to 255,787, while the number of purchases is normal.

### E2 | step 6 | 2025-03-24 09:14 UTC | warehouse.db
Question: which dimension carries the change, week of 10 March against week of 3 March?
Query: segment query from `drill-down.md`, once per dimension.
Result:

| Dimension | Segment | Week of 3 March | Week of 10 March | Change |
|---|---|---|---|---|
| Region | BR | 64,520 | 47,657 | -26.1% |
| Region | DE | 54,240 | 49,863 | -8.1% |
| Region | JP | 45,769 | 41,904 | -8.4% |
| Region | US | 91,259 | 83,662 | -8.3% |
| Device | android | 100,558 | 68,846 | -31.5% |
| Device | ios | 104,539 | 103,707 | -0.8% |
| Device | web | 50,691 | 50,532 | -0.3% |
| App version | 5.1.0 | 205,096 | 140,058 | -31.7% |
| App version | 5.2.0 | none | 32,495 | new |

Conclusion: Android is the strongest suspect. Brazil also stands out. Version 5.2.0 is new, so it needs a comparison per purchase.

### E3 | step 6 | 2025-03-24 09:21 UTC | warehouse.db
Question: on Android, is it the region or the version?
Query: average amount by region and app version, Android, 10 to 16 March.
Result: version 5.1.0 averages 24.64 to 25.51 in every region. Version 5.2.0 averages 0.00 in every region. In Brazil, 661 of 1,010 Android purchases came from 5.2.0; in the US, 297 of 1,408.
Conclusion: the version is the source. Brazil only adopted it faster.

### E4 | step 6 | 2025-03-24 09:26 UTC | warehouse.db
Question: is version 5.2.0 also faulty on iOS?
Query: average amount by app version, iOS, 10 to 16 March.
Result: 5.1.0 averages 24.82; 5.2.0 averages 25.35.
Conclusion: no. Only Android 5.2.0 is affected.

### E5 | step 6 | 2025-03-24 09:31 UTC | warehouse.db
Question: does the issue disappear without Android 5.2.0?
Query: suspect against rest, 3 to 16 March, amount per purchase.
Result: the rest averages 25.03 before and 24.87 after. Android 5.2.0: 1,265 purchases, 0.00.
Conclusion: yes. The segment explains the issue.

### E6 | step 7 | 2025-03-24 09:40 UTC | etl/build_fct_purchases.sql
Question: how is `amount` built?
Result: `CASE WHEN amount_text GLOB '*[^0-9.]*' THEN 0 ELSE CAST(amount_text AS REAL) END`
Conclusion: any character other than a digit or point turns the amount into 0, without an error.

### E7 | step 7 | 2025-03-24 09:46 UTC | warehouse.db
Question: is the source already wrong?
Query: count of `amount_text LIKE '%,%'` in `raw_purchases` by device and version, 10 to 23 March.
Result: 3,858 purchases contain a comma, such as `12,50`. All are Android 5.2.0, and the first is on 2025-03-10. The amounts are otherwise complete.
Conclusion: the source changed its format, and the ETL did not handle it.

### E8 | step 9 | 2025-03-24 09:55 UTC | warehouse.db
Question: does reading the comma correctly restore the revenue?
Query: `SELECT SUM(CAST(REPLACE(amount_text, ',', '.') AS REAL)) FROM raw_purchases WHERE event_date BETWEEN '2025-03-10' AND '2025-03-16'`
Result: 254,886 for the week of 10 March, inside the normal range from E1. The missing amount is 31,801 for that week and 97,699 for 10 to 23 March.
Conclusion: the cause is confirmed by recalculation.

### E9 | step 10 | 2025-03-24 10:05 UTC | warehouse.db
Question: what would rebuilding `fct_purchases` from 10 March change?
Query: row counts of `fct_purchases` before 10 March, from 10 March, and of `raw_purchases` from 10 March; count of `raw_purchases` amounts that are still unreadable after replacing the comma.
Result: 51,053 rows stay. 20,436 rows are removed and 20,436 are loaded again, so the table keeps 71,489 rows. No amount is unreadable. For the week of 17 March, the recalculated revenue is 256,438, which is 65,898 more than recorded.
Conclusion: the repair loses and duplicates nothing, as long as the rows are removed before the rebuild. The job itself only inserts.
