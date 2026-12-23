# Data RCA: revenue understated for Android app version 5.2.0

> Example with made-up data, from the `app_version` [test scenario](../evals/README.md).

| | |
|---|---|
| **Status** | Root cause found |
| **Issue type** | Changed over time |
| **Severity** | Medium |
| **Confidence in root cause** | Confirmed |
| **Author** | Data team, with Claude |
| **Report date** | 2025-03-24 |
| **Affected data** | `fct_purchases.amount`, revenue dashboard |
| **Affected records** | Android, app version 5.2.0 |
| **Origin** | Source change not handled by `etl/build_fct_purchases.sql` |
| **Repeat issue** | Not checked: no issue tracker or messenger was connected |
| **Onset** | Sudden for the affected version; gradual in the total, as users updated |
| **Evidence log** | [rca-2025-03-24-android-revenue-evidence.md](rca-2025-03-24-android-revenue-evidence.md) |
| **Affected period** | 2025-03-10, ongoing |

## 1. Summary

Since 10 March, the dashboard has shown too little revenue, although customers bought as much as usual. Android app version 5.2.0 sends amounts with a decimal comma (`12,50`), and the daily job replaces any amount it cannot read with 0. By 23 March, 97,699 EUR was missing from the reports (E8). The original amounts are intact, so the data can be repaired. The fix is proposed but not yet applied.

## 2. Issue

- **Expected:** 253,385 to 255,787 EUR a week, the range of the five weeks before (E1)
- **Actual:** 223,085 EUR in the week of 10 March and 190,539 EUR in the week of 17 March (E1)
- **Difference:** 31,801 EUR and 65,898 EUR below the recalculated revenue (E8)
- **How it was detected:** the store team reported normal order numbers while the dashboard fell

## 3. Impact

- **Rows affected:** 3,858 of 20,436 purchases from 10 to 23 March, or 18.9% (E7, E9)
- **Downstream tables and reports:** revenue dashboard. Other uses of `fct_purchases` were not checked
- **Business effect:** internal revenue figures are too low. No customer was charged incorrectly as far as this data shows; the payment system was not checked

## 4. Narrowing down

**Baseline:** 3 to 9 March  **Normal range:** 253,385 to 255,787 EUR a week  **Bad period:** 10 to 16 March  **Metric:** sum of `amount`

**Path:** All (-12.8%) → Android (-31.5%) → app version 5.2.0 (0 EUR per purchase) → the same in every region: stop

| Dimension | Segment | Baseline | Bad period | Change % | Finding |
|---|---|---|---|---|---|
| Device | Android | 100,558 | 68,846 | -31.5% | Source |
| Device | iOS | 104,539 | 103,707 | -0.8% | Not involved |
| Region | Brazil | 64,520 | 47,657 | -26.1% | Correlated: adopted 5.2.0 fastest (E3) |
| Region | United States | 91,259 | 83,662 | -8.3% | Correlated |
| Version | Android 5.2.0 | New | 0 | | Source (E3) |
| Version | iOS 5.2.0 | New | 25.35 per purchase | | Not involved (E4) |

- **Onset:** the first affected purchase is on 10 March, the first day of version 5.2.0 (E7)
- **Without the segment:** the average purchase is 24.87 EUR, against 25.03 EUR before (E5)

## 5. Timeline

Time zone: UTC

| Date | Event | Source |
|---|---|---|
| 2025-03-09 | Last correct day | E1, E7 |
| 2025-03-10 | First purchases from Android 5.2.0, all recorded as 0 | E7 |
| 2025-03-24 | Investigated | E1 |

## 6. Similar issues

Not checked: no issue tracker, messenger or version control system was connected.

## 7. ETL trace

**Path:** `dashboard: not checked ← fct_purchases: INTRODUCED ← raw_purchases: complete, but in a new format`

| Table | Built by | Source tables | Expected | Actual | Verdict |
|---|---|---|---|---|---|
| `fct_purchases` | `etl/build_fct_purchases.sql` | `raw_purchases` | 254,886 | 223,085 | Introduced: broken contract (E6, E8) |
| `raw_purchases` | Mobile and web apps | | Decimal point | Decimal comma | Format changed (E7) |

**Commits reviewed:** none. The repository history was not available.

## 8. Hypotheses tested

| # | Hypothesis | Check | Result | Evidence | Verdict |
|---|---|---|---|---|---|
| 1 | Fewer purchases | Weekly count | Normal | E1 | Rejected |
| 2 | Problem in Brazil | Region by version | Version 5.1.0 is normal in Brazil | E3 | Rejected |
| 3 | Version 5.2.0 faulty on all devices | iOS by version | iOS is normal | E4 | Rejected |
| 4 | Amounts from Android 5.2.0 cannot be read | Raw values, recalculation | Comma in all affected rows; revenue restored | E7, E8 | Confirmed |

## 9. Root cause

Android 5.2.0 began sending amounts with a decimal comma. The ETL accepts only digits and a point, and turns everything else into 0 without raising an error. The total fell gradually because users updated over several days.

- **Contributing factors:** `amount_text` has no agreed format, and unreadable values become 0 instead of null or an error
- **Why it was not caught earlier:** no check on the share of zero amounts was found in the ETL code
- **Unexplained remainder:** none. The recalculated week is within the normal range

## 10. Resolution

Everything here is a proposal unless it is marked Done.

| Step | Description | Status |
|---|---|---|
| **Contain** | Add a note to the dashboard: revenue from 10 March is too low | Proposed |
| **Fix** | Accept a decimal comma in the ETL, and turn unreadable amounts into null with an alert | Proposed |
| **Repair data** | Rebuild `fct_purchases` from 10 March. Keep a copy of the current table for rollback | Proposed |
| **Repair test** | Removes and loads the same 20,436 rows; the table keeps 71,489 rows, no amount stays at zero, and no valid source record is missing (E9) | Tested on paper |
| **Verify** | Rerun E1. Now: 223,085 EUR for the week of 10 March. After the repair: 254,886 EUR (E8) | Proposed |

## 11. Actions

| Action | Type | Owner | Due | Status |
|---|---|---|---|---|
| Update the amount parsing and rebuild from 10 March | Fix, repair | TBD | TBD | Proposed |
| Send amounts with a decimal point in the next Android release | Fix | TBD | TBD | Proposed |
| Alert when more than 0.5% of amounts are zero or null, by app version | Detect | TBD | TBD | Proposed |
| Agree on a number format between the app and data teams | Prevent | TBD | TBD | Proposed |

## 12. Open questions

- Does the format depend on the phone's language settings? All Android 5.2.0 purchases are affected in all four regions, which suggests not. The Android team can confirm.
- Do other tables read `amount_text`?

## Appendix A: data sources and tables

| Table | System | Partition | Grain and key | Relevant field descriptions and caveats |
|---|---|---|---|---|
| `raw_purchases` | warehouse.db | `event_date`, daily, UTC | Purchase event, `event_id` | `amount_text`: EUR exactly as sent by the client |
| `fct_purchases` | warehouse.db | `event_date`, daily, UTC | Purchase event, `event_id` | `amount`: EUR; 0 when unreadable, which is not documented |

**Sources not accessible:** issue tracker, messenger, version control history, payment system, dashboard settings

## Appendix B: evidence

See the [evidence log](rca-2025-03-24-android-revenue-evidence.md).
