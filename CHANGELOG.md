# Changelog

## 0.4.0

### Added

- Separate routes for each issue type: changed over time, two systems disagree, stale or missing data, and faulty records
- Guides for comparing two systems and for reading job runs and logs
- Evidence log, written during the analysis and cited in the report
- Read-only guard that asks for confirmation before anything that looks like a data change or job rerun
- Dashboard and report layer checks
- Short note for false alarms
- Table description queries for Redshift and MySQL
- Test scenarios, quick checks and an example report
- Automatic reminder to log evidence, and a check for report numbers that are not in the log
- Check of the proposed repair, so that it does not lose or duplicate rows

### Changed

- Baselines use the normal range of at least four earlier weeks, not a single week
- Fixes in the report are marked Proposed, Approved or Done
- Keys are treated as possible personal data
- The guides to read before each step are listed at the top of the skill
- The skill description says when not to use it

### Fixed

- SQL checks filter on the partition column and return aggregated results
- Removed a cast that failed on BigQuery, and a duplicate segment check

## 0.3.1

- MIT license

## 0.3.0

- First public version
