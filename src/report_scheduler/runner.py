"""Report runner with retry policy and history recording."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

from .generate import generate_from_file
from .history import HistoryStore, RunRecord
from .tasks import ReportTask


@dataclass(frozen=True)
class RetryPolicy:
    """Retry a failed run up to ``max_attempts`` times in total.

    ``interval_seconds`` is slept between attempts (not after the last
    one).  ``max_attempts=1`` disables retrying.
    """

    max_attempts: int = 3
    interval_seconds: float = 0.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.interval_seconds < 0:
            raise ValueError("interval_seconds must be >= 0")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Runner:
    """Executes report tasks, retrying failures and recording history.

    ``sleep_fn`` and ``clock_fn`` are injectable so tests (and demos) can
    control time without real waiting.
    """

    def __init__(self, history: HistoryStore | None = None,
                 retry_policy: RetryPolicy | None = None,
                 sleep_fn=time.sleep, clock_fn=_now_iso,
                 monotonic_fn=time.monotonic):
        self.history = history if history is not None else HistoryStore()
        self.retry_policy = retry_policy if retry_policy is not None else RetryPolicy()
        self.sleep_fn = sleep_fn
        self.clock_fn = clock_fn
        self.monotonic_fn = monotonic_fn

    def execute(self, task_name: str, operation, output_path=None) -> RunRecord:
        """Run ``operation()`` with retries; record and return the outcome.

        ``operation`` is any zero-argument callable.  On success the record
        has status ``success`` and the number of attempts used.  When all
        attempts fail the record has status ``failed`` and carries the
        last error message.  Exactly one history record is written per
        ``execute`` call.
        """
        started_at = self.clock_fn()
        start_mono = self.monotonic_fn()
        last_error: str | None = None
        attempts = 0
        for attempt in range(1, self.retry_policy.max_attempts + 1):
            attempts = attempt
            try:
                operation()
                record = RunRecord(
                    task_name=task_name,
                    started_at=started_at,
                    finished_at=self.clock_fn(),
                    status="success",
                    duration_seconds=self.monotonic_fn() - start_mono,
                    attempts=attempts,
                    error=None,
                    output_path=str(output_path) if output_path is not None else None,
                )
                return self.history.add(record)
            except Exception as exc:  # noqa: BLE001 - record any failure
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.retry_policy.max_attempts:
                    self.sleep_fn(self.retry_policy.interval_seconds)
        record = RunRecord(
            task_name=task_name,
            started_at=started_at,
            finished_at=self.clock_fn(),
            status="failed",
            duration_seconds=self.monotonic_fn() - start_mono,
            attempts=attempts,
            error=last_error,
            output_path=str(output_path) if output_path is not None else None,
        )
        return self.history.add(record)

    def run(self, task: ReportTask, source_path, output_path=None) -> RunRecord:
        """Generate ``task``'s report from ``source_path`` with retries."""
        def _operation():
            return generate_from_file(task, source_path, output_path)

        return self.execute(task.name, _operation, output_path=output_path)

    def due_tasks(self, tasks, after: datetime) -> list[tuple[ReportTask, datetime]]:
        """Tasks paired with their next run time after ``after`` (soonest first).

        A small scheduling helper for callers that poll: it does not run
        anything itself.
        """
        pairs = [(task, task.schedule.next_run(after)) for task in tasks]
        return sorted(pairs, key=lambda p: p[1])
