"""Demo: define a sales report task, schedule it, generate it, retry a
flaky source, and summarise run history.

Run with:  PYTHONPATH=src python3 examples/demo.py
"""

import tempfile
from datetime import datetime
from pathlib import Path

from report_scheduler import (
    Aggregation,
    HistoryStore,
    ReportTask,
    RetryPolicy,
    Runner,
    Schedule,
    generate_report,
    parse_csv_text,
)

SALES_CSV = """region,product,amount
north,apple,120
north,pear,80
south,apple,95
south,pear,60
north,apple,40
east,apple,150
"""


def main() -> None:
    task = ReportTask(
        name="daily-sales",
        schedule=Schedule.daily(hour=9, minute=0),
        group_by=["region"],
        aggregations=[
            Aggregation("amount", "sum"),
            Aggregation("amount", "avg"),
            Aggregation("*", "count"),
        ],
        source_format="csv",
        output_format="markdown",
        title="Daily Sales Report",
    )

    print("== schedule ==")
    print("task:", task.name, "|", task.schedule.describe())
    after = datetime(2026, 1, 15, 10, 30)
    print("next runs after 2026-01-15 10:30:")
    for run in task.schedule.next_runs(after, 3):
        print(" ", run.strftime("%Y-%m-%d %H:%M"))

    print()
    print("== monthly short-month handling ==")
    monthly = Schedule.monthly(day=31, hour=9, minute=0)
    feb = monthly.next_run(datetime(2026, 2, 1, 0, 0))
    print("monthly day=31, next run after 2026-02-01:", feb.strftime("%Y-%m-%d %H:%M"))

    print()
    print("== markdown report ==")
    rows = parse_csv_text(SALES_CSV)
    print(generate_report(task, rows), end="")

    print()
    print("== csv report ==")
    csv_task = ReportTask(
        name="daily-sales-csv",
        schedule=task.schedule,
        group_by=["region"],
        aggregations=task.aggregations,
        output_format="csv",
    )
    print(generate_report(csv_task, rows), end="")

    print()
    print("== run with retry on a flaky source ==")
    history = HistoryStore()
    runner = Runner(history=history,
                    retry_policy=RetryPolicy(max_attempts=3, interval_seconds=0),
                    sleep_fn=lambda _s: None)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "sales.csv"
        source.write_text(SALES_CSV, encoding="utf-8")
        out = Path(tmp) / "report.md"

        # Simulate a source that is unavailable for the first two attempts:
        # the file only "appears" on the third attempt.
        real_source = Path(tmp) / "sales-real.csv"
        source.rename(real_source)
        attempts = {"n": 0}

        def flaky_run():
            attempts["n"] += 1
            if attempts["n"] == 3:
                real_source.rename(source)
            return _generate(task, source, out)

        record = runner.execute(task.name, flaky_run, output_path=out)
        print("status:", record.status)
        print("attempts:", record.attempts)
        print("report file written:", out.exists())

        # One permanently failing run, to show history summaries.
        missing = Path(tmp) / "missing.csv"
        failed = runner.execute(task.name, lambda: _generate(task, missing, out))
        print("failing run status:", failed.status)
        print("failing run attempts:", failed.attempts)

    print()
    print("== history summary ==")
    summary = history.summary(task.name)
    print("total:", summary["total"])
    print("success:", summary["success"])
    print("failed:", summary["failed"])
    print("success_rate:", summary["success_rate"])
    print("recent failures:", len(summary["recent_failures"]))


def _generate(task, source, out):
    from report_scheduler import generate_from_file

    return generate_from_file(task, source, out)


if __name__ == "__main__":
    main()
