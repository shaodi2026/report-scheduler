import json
import tempfile
import unittest
from pathlib import Path

from report_scheduler.history import HistoryStore, RunRecord
from report_scheduler.runner import RetryPolicy, Runner
from report_scheduler.schedule import Schedule
from report_scheduler.tasks import Aggregation, ReportTask


class FlakySource:
    """Controllable failure source: fails ``failures`` times, then works."""

    def __init__(self, failures, result="ok"):
        self.failures_left = failures
        self.calls = 0
        self.result = result

    def __call__(self):
        self.calls += 1
        if self.failures_left > 0:
            self.failures_left -= 1
            raise RuntimeError(f"simulated failure #{self.calls}")
        return self.result


def make_runner(history=None, max_attempts=3, interval=0.5):
    sleeps = []
    runner = Runner(history=history or HistoryStore(),
                    retry_policy=RetryPolicy(max_attempts=max_attempts,
                                             interval_seconds=interval),
                    sleep_fn=sleeps.append)
    return runner, sleeps


class TestRetry(unittest.TestCase):
    def test_success_first_try(self):
        runner, sleeps = make_runner()
        src = FlakySource(failures=0)
        record = runner.execute("t", src)
        self.assertEqual(record.status, "success")
        self.assertEqual(record.attempts, 1)
        self.assertIsNone(record.error)
        self.assertEqual(sleeps, [])
        self.assertEqual(src.calls, 1)

    def test_retry_then_success(self):
        runner, sleeps = make_runner(max_attempts=3, interval=0.5)
        src = FlakySource(failures=2)
        record = runner.execute("t", src)
        self.assertEqual(record.status, "success")
        self.assertEqual(record.attempts, 3)
        self.assertEqual(src.calls, 3)
        # slept between attempts only: after attempt 1 and 2, not after success
        self.assertEqual(sleeps, [0.5, 0.5])

    def test_retry_exhausted_marks_failed(self):
        runner, sleeps = make_runner(max_attempts=3, interval=0.25)
        src = FlakySource(failures=99)
        record = runner.execute("t", src)
        self.assertEqual(record.status, "failed")
        self.assertEqual(record.attempts, 3)
        self.assertEqual(src.calls, 3)
        self.assertIn("RuntimeError", record.error)
        self.assertIn("simulated failure #3", record.error)
        self.assertEqual(sleeps, [0.25, 0.25])  # no sleep after last attempt

    def test_max_attempts_one_disables_retry(self):
        runner, sleeps = make_runner(max_attempts=1)
        record = runner.execute("t", FlakySource(failures=1))
        self.assertEqual(record.status, "failed")
        self.assertEqual(record.attempts, 1)
        self.assertEqual(sleeps, [])

    def test_exactly_one_history_record_per_execute(self):
        history = HistoryStore()
        runner, _ = make_runner(history=history)
        runner.execute("t", FlakySource(failures=2))
        runner.execute("t", FlakySource(failures=99))
        self.assertEqual(len(history.all()), 2)

    def test_retry_policy_validation(self):
        with self.assertRaises(ValueError):
            RetryPolicy(max_attempts=0)
        with self.assertRaises(ValueError):
            RetryPolicy(interval_seconds=-1)


class TestRunFromFile(unittest.TestCase):
    def _task(self):
        return ReportTask(
            name="daily-sales",
            schedule=Schedule.daily(9, 0),
            group_by=["region"],
            aggregations=[Aggregation("amount", "sum")],
            source_format="csv",
            output_format="markdown",
            title="Daily Sales",
        )

    def test_run_writes_report_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "sales.csv"
            src.write_text("region,amount\nnorth,10\nnorth,5\n", encoding="utf-8")
            out = Path(tmp) / "out" / "report.md"
            runner, _ = make_runner()
            record = runner.run(self._task(), src, out)
            self.assertEqual(record.status, "success")
            self.assertEqual(record.output_path, str(out))
            text = out.read_text(encoding="utf-8")
            self.assertIn("| north | 15 |", text)

    def test_run_missing_file_fails_after_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner, _ = make_runner(max_attempts=2)
            record = runner.run(self._task(), Path(tmp) / "missing.csv")
            self.assertEqual(record.status, "failed")
            self.assertEqual(record.attempts, 2)
            self.assertIn("FileNotFoundError", record.error)

    def test_run_json_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "data.json"
            src.write_text(json.dumps([{"region": "a", "amount": 3},
                                       {"region": "a", "amount": 4}]),
                           encoding="utf-8")
            task = self._task()
            task.source_format = "json"
            task.output_format = "csv"
            runner, _ = make_runner()
            record = runner.run(task, src, Path(tmp) / "r.csv")
            self.assertEqual(record.status, "success")
            self.assertEqual((Path(tmp) / "r.csv").read_text(encoding="utf-8"),
                             "region,amount_sum\na,7\n")

    def test_due_tasks_sorted_by_next_run(self):
        from datetime import datetime
        runner, _ = make_runner()
        late = ReportTask(name="late", schedule=Schedule.daily(18, 0),
                          aggregations=[Aggregation("*", "count")])
        early = ReportTask(name="early", schedule=Schedule.daily(6, 0),
                           aggregations=[Aggregation("*", "count")])
        pairs = runner.due_tasks([late, early], datetime(2026, 1, 15, 0, 0))
        self.assertEqual([t.name for t, _ in pairs], ["early", "late"])


class TestHistory(unittest.TestCase):
    def _record(self, name, status, attempts=1, error=None):
        return RunRecord(task_name=name, started_at="2026-01-15T09:00:00",
                         finished_at="2026-01-15T09:00:01", status=status,
                         duration_seconds=1.0, attempts=attempts, error=error)

    def test_summary_counts_and_success_rate(self):
        history = HistoryStore()
        history.add(self._record("a", "success"))
        history.add(self._record("a", "failed", attempts=3, error="boom"))
        history.add(self._record("a", "success"))
        history.add(self._record("b", "failed", error="bad"))
        summary = history.summary()
        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["success"], 2)
        self.assertEqual(summary["failed"], 2)
        self.assertAlmostEqual(summary["success_rate"], 0.5)
        self.assertEqual(summary["total_attempts"], 6)

        only_a = history.summary("a")
        self.assertEqual(only_a["total"], 3)
        self.assertAlmostEqual(only_a["success_rate"], 2 / 3)

    def test_summary_recent_failures_newest_first(self):
        history = HistoryStore()
        history.add(self._record("a", "failed", error="first"))
        history.add(self._record("a", "success"))
        history.add(self._record("a", "failed", error="second"))
        summary = history.summary("a")
        errors = [f["error"] for f in summary["recent_failures"]]
        self.assertEqual(errors, ["second", "first"])
        self.assertEqual(summary["last_run"]["status"], "failed")

    def test_summary_empty(self):
        summary = HistoryStore().summary()
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["success_rate"], 0.0)
        self.assertIsNone(summary["last_run"])
        self.assertEqual(summary["recent_failures"], [])

    def test_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            store = HistoryStore(path)
            store.add(self._record("a", "success"))
            store.add(self._record("a", "failed", attempts=2, error="x"))
            reloaded = HistoryStore(path)
            self.assertEqual(len(reloaded.all()), 2)
            self.assertEqual(reloaded.all()[1].error, "x")
            self.assertEqual(reloaded.summary("a")["failed"], 1)

    def test_record_status_validation(self):
        with self.assertRaises(ValueError):
            self._record("a", "running")


if __name__ == "__main__":
    unittest.main()
