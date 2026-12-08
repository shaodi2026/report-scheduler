# Changelog

## 0.1.0

Initial release.

- Report task definitions: CSV/JSON data sources, grouping with
  sum/count/avg/max/min aggregations, Markdown and CSV output.
- Schedules: daily, weekly (chosen weekdays) and monthly (chosen day,
  month-end, and short-month clamping such as day 31 landing on
  February 28/29), each with a fixed time of day and exact next-run
  computation.
- Runner with configurable retry policy (max attempts, interval between
  attempts); exhausted retries are recorded as failed.
- Run history with optional JSON persistence and summaries (totals,
  success rate, recent failures, average duration).
- Test suite with randomised cross-checks: next-run times against an
  independent day-by-day brute-force scan, aggregations against an
  independently written reference implementation, and retry behaviour
  against a controllable failing source.
