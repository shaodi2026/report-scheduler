"""Schedule definitions and next-run computation.

Three schedule kinds are supported:

- ``daily``   -- every day at ``hour:minute``.
- ``weekly``  -- on the given weekdays (Monday=0 ... Sunday=6) at ``hour:minute``.
- ``monthly`` -- on a given day of month at ``hour:minute``.  Short months
  are handled by clamping: a task set for the 31st runs on the last day of
  February (28th, or 29th in a leap year).  Setting ``month_end=True``
  means "always the last day of the month", regardless of ``day``.

``next_run(after)`` returns the first scheduled moment strictly after
``after``.  All datetimes are naive local times; the caller decides which
timezone the wall-clock time refers to.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime, timedelta

KINDS = ("daily", "weekly", "monthly")


def _last_day(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


@dataclass(frozen=True)
class Schedule:
    """A recurring schedule with a fixed time of day."""

    kind: str
    hour: int = 9
    minute: int = 0
    weekdays: tuple[int, ...] = ()
    day: int | None = None
    month_end: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {self.kind!r}")
        if not 0 <= self.hour <= 23:
            raise ValueError(f"hour must be 0-23, got {self.hour}")
        if not 0 <= self.minute <= 59:
            raise ValueError(f"minute must be 0-59, got {self.minute}")
        if self.kind == "weekly":
            if not self.weekdays:
                raise ValueError("weekly schedule needs at least one weekday")
            for wd in self.weekdays:
                if not 0 <= wd <= 6:
                    raise ValueError(f"weekday must be 0-6 (Mon-Sun), got {wd}")
            # normalise: sorted, de-duplicated (frozen dataclass workaround)
            object.__setattr__(self, "weekdays", tuple(sorted(set(self.weekdays))))
        if self.kind == "monthly":
            if self.month_end:
                if self.day is not None and not 1 <= self.day <= 31:
                    raise ValueError(f"day must be 1-31, got {self.day}")
            else:
                if self.day is None:
                    raise ValueError("monthly schedule needs day (1-31) or month_end=True")
                if not 1 <= self.day <= 31:
                    raise ValueError(f"day must be 1-31, got {self.day}")

    # -- constructors -------------------------------------------------------

    @classmethod
    def daily(cls, hour: int = 9, minute: int = 0) -> "Schedule":
        return cls(kind="daily", hour=hour, minute=minute)

    @classmethod
    def weekly(cls, weekdays, hour: int = 9, minute: int = 0) -> "Schedule":
        return cls(kind="weekly", hour=hour, minute=minute, weekdays=tuple(weekdays))

    @classmethod
    def monthly(cls, day: int | None = None, hour: int = 9, minute: int = 0,
                month_end: bool = False) -> "Schedule":
        return cls(kind="monthly", hour=hour, minute=minute, day=day,
                   month_end=month_end)

    # -- matching -----------------------------------------------------------

    def matches_date(self, d) -> bool:
        """True if the schedule fires on date ``d`` (a ``datetime.date``)."""
        if self.kind == "daily":
            return True
        if self.kind == "weekly":
            return d.weekday() in self.weekdays
        # monthly
        last = _last_day(d.year, d.month)
        effective = last if self.month_end else min(self.day, last)
        return d.day == effective

    def _candidate(self, d) -> datetime:
        return datetime(d.year, d.month, d.day, self.hour, self.minute)

    def next_run(self, after: datetime) -> datetime:
        """First scheduled moment strictly after ``after``."""
        if not isinstance(after, datetime):
            raise TypeError("after must be a datetime")
        d = after.date()
        # Any valid schedule fires at least once within ~62 days
        # (monthly is the sparsest), so a bounded day scan is exact.
        for _ in range(400):
            if self.matches_date(d):
                cand = self._candidate(d)
                if cand > after:
                    return cand
            d += timedelta(days=1)
        raise RuntimeError("no next run found within 400 days")  # pragma: no cover

    def next_runs(self, after: datetime, count: int) -> list[datetime]:
        """The next ``count`` scheduled moments after ``after``."""
        if count < 0:
            raise ValueError("count must be >= 0")
        out: list[datetime] = []
        cursor = after
        for _ in range(count):
            cursor = self.next_run(cursor)
            out.append(cursor)
        return out

    def describe(self) -> str:
        t = f"{self.hour:02d}:{self.minute:02d}"
        if self.kind == "daily":
            return f"daily at {t}"
        if self.kind == "weekly":
            names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            days = ",".join(names[w] for w in self.weekdays)
            return f"weekly on {days} at {t}"
        if self.month_end:
            return f"monthly on last day at {t}"
        return f"monthly on day {self.day} at {t}"
