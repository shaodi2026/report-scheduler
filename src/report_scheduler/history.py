"""Run history: records of every execution, with summary queries."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class RunRecord:
    task_name: str
    started_at: str          # ISO-8601 local time
    finished_at: str         # ISO-8601 local time
    status: str              # "success" or "failed"
    duration_seconds: float
    attempts: int = 1
    error: str | None = None
    output_path: str | None = None

    def __post_init__(self) -> None:
        if self.status not in ("success", "failed"):
            raise ValueError(f"status must be 'success' or 'failed', got {self.status!r}")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RunRecord":
        return cls(**data)


class HistoryStore:
    """In-memory run history with optional JSON file persistence."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else None
        self._records: list[RunRecord] = []
        if self.path is not None and self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._records = [RunRecord.from_dict(item) for item in raw]

    def add(self, record: RunRecord) -> RunRecord:
        self._records.append(record)
        self._save()
        return record

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = [r.to_dict() for r in self._records]
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    def all(self) -> list[RunRecord]:
        return list(self._records)

    def for_task(self, task_name: str) -> list[RunRecord]:
        return [r for r in self._records if r.task_name == task_name]

    def summary(self, task_name: str | None = None,
                recent_failure_limit: int = 5) -> dict:
        """Aggregate statistics over all runs (or one task's runs).

        Returns total/success/failed counts, success_rate (0.0-1.0; 0.0
        when there are no runs), the most recent run, and the most recent
        failures (newest first, capped at ``recent_failure_limit``).
        """
        records = self._records if task_name is None else self.for_task(task_name)
        total = len(records)
        success = sum(1 for r in records if r.status == "success")
        failed = total - success
        failures = [r for r in records if r.status == "failed"]
        return {
            "task_name": task_name,
            "total": total,
            "success": success,
            "failed": failed,
            "success_rate": (success / total) if total else 0.0,
            "last_run": records[-1].to_dict() if records else None,
            "recent_failures": [r.to_dict() for r in failures[-recent_failure_limit:]][::-1]
            if recent_failure_limit > 0 else [],
            "total_attempts": sum(r.attempts for r in records),
            "avg_duration_seconds": (
                sum(r.duration_seconds for r in records) / total) if total else 0.0,
        }
