import calendar
import random
import unittest
from datetime import datetime, timedelta

from report_scheduler.schedule import Schedule


def brute_next_run(schedule, after):
    """Independent reference: scan day by day, check each date directly."""
    d = after.date()
    for _ in range(800):
        if schedule.kind == "daily":
            fires = True
        elif schedule.kind == "weekly":
            fires = d.weekday() in schedule.weekdays
        else:  # monthly
            last = calendar.monthrange(d.year, d.month)[1]
            effective = last if schedule.month_end else min(schedule.day, last)
            fires = d.day == effective
        if fires:
            cand = datetime(d.year, d.month, d.day, schedule.hour, schedule.minute)
            if cand > after:
                return cand
        d += timedelta(days=1)
    raise AssertionError("brute force found no run")


class TestScheduleBasics(unittest.TestCase):
    def test_daily_later_today(self):
        s = Schedule.daily(hour=9, minute=30)
        self.assertEqual(s.next_run(datetime(2026, 1, 15, 8, 0)),
                         datetime(2026, 1, 15, 9, 30))

    def test_daily_strictly_after(self):
        s = Schedule.daily(hour=9, minute=30)
        self.assertEqual(s.next_run(datetime(2026, 1, 15, 9, 30)),
                         datetime(2026, 1, 16, 9, 30))

    def test_daily_across_month_boundary(self):
        s = Schedule.daily(hour=0, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 1, 31, 23, 59)),
                         datetime(2026, 2, 1, 0, 0))

    def test_weekly_single_day(self):
        # 2026-01-15 is a Thursday; next Monday (0) is 2026-01-19.
        s = Schedule.weekly([0], hour=10, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 1, 15, 12, 0)),
                         datetime(2026, 1, 19, 10, 0))

    def test_weekly_multiple_days(self):
        s = Schedule.weekly([2, 4], hour=18, minute=15)  # Wed, Fri
        got = s.next_runs(datetime(2026, 1, 15, 0, 0), 3)  # Thu
        self.assertEqual(got, [datetime(2026, 1, 16, 18, 15),
                               datetime(2026, 1, 21, 18, 15),
                               datetime(2026, 1, 23, 18, 15)])

    def test_weekly_same_day_before_time(self):
        s = Schedule.weekly([3], hour=20, minute=0)  # Thursday
        self.assertEqual(s.next_run(datetime(2026, 1, 15, 9, 0)),
                         datetime(2026, 1, 15, 20, 0))

    def test_monthly_plain(self):
        s = Schedule.monthly(day=5, hour=9, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 1, 15, 0, 0)),
                         datetime(2026, 2, 5, 9, 0))

    def test_monthly_31st_clamps_in_february_non_leap(self):
        s = Schedule.monthly(day=31, hour=9, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 2, 1, 0, 0)),
                         datetime(2026, 2, 28, 9, 0))

    def test_monthly_31st_clamps_in_february_leap(self):
        s = Schedule.monthly(day=31, hour=9, minute=0)
        self.assertEqual(s.next_run(datetime(2024, 2, 1, 0, 0)),
                         datetime(2024, 2, 29, 9, 0))

    def test_monthly_31st_clamps_in_april(self):
        s = Schedule.monthly(day=31, hour=9, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 4, 1, 0, 0)),
                         datetime(2026, 4, 30, 9, 0))

    def test_monthly_month_end(self):
        s = Schedule.monthly(month_end=True, hour=23, minute=59)
        self.assertEqual(s.next_run(datetime(2026, 2, 10, 0, 0)),
                         datetime(2026, 2, 28, 23, 59))
        self.assertEqual(s.next_run(datetime(2026, 2, 28, 23, 59)),
                         datetime(2026, 3, 31, 23, 59))

    def test_monthly_year_rollover(self):
        s = Schedule.monthly(day=1, hour=8, minute=0)
        self.assertEqual(s.next_run(datetime(2026, 12, 31, 12, 0)),
                         datetime(2027, 1, 1, 8, 0))

    def test_next_runs_count_and_order(self):
        s = Schedule.daily(hour=6, minute=0)
        got = s.next_runs(datetime(2026, 3, 1, 0, 0), 5)
        self.assertEqual(len(got), 5)
        self.assertEqual(got, sorted(got))
        self.assertEqual(s.next_runs(datetime(2026, 3, 1, 0, 0), 0), [])

    def test_describe(self):
        self.assertIn("daily", Schedule.daily(9, 5).describe())
        self.assertIn("09:05", Schedule.daily(9, 5).describe())
        self.assertIn("last day", Schedule.monthly(month_end=True).describe())

    def test_validation(self):
        with self.assertRaises(ValueError):
            Schedule(kind="hourly")
        with self.assertRaises(ValueError):
            Schedule.daily(hour=24)
        with self.assertRaises(ValueError):
            Schedule.daily(minute=60)
        with self.assertRaises(ValueError):
            Schedule.weekly([])
        with self.assertRaises(ValueError):
            Schedule.weekly([7])
        with self.assertRaises(ValueError):
            Schedule.monthly(day=32)
        with self.assertRaises(ValueError):
            Schedule.monthly(day=0)
        with self.assertRaises(ValueError):
            Schedule.monthly()  # no day, no month_end
        with self.assertRaises(TypeError):
            Schedule.daily().next_run("2026-01-01")
        with self.assertRaises(ValueError):
            Schedule.daily().next_runs(datetime(2026, 1, 1), -1)

    def test_weekdays_normalised(self):
        s = Schedule.weekly([4, 0, 4, 2])
        self.assertEqual(s.weekdays, (0, 2, 4))


class TestScheduleRandomAgainstBruteForce(unittest.TestCase):
    def test_random_schedules_match_brute_force(self):
        rng = random.Random(20261209)
        cases = 0
        for _ in range(600):
            kind = rng.choice(["daily", "weekly", "monthly"])
            hour = rng.randint(0, 23)
            minute = rng.randint(0, 59)
            if kind == "daily":
                schedule = Schedule.daily(hour, minute)
            elif kind == "weekly":
                days = rng.sample(range(7), rng.randint(1, 4))
                schedule = Schedule.weekly(days, hour, minute)
            else:
                if rng.random() < 0.3:
                    schedule = Schedule.monthly(month_end=True, hour=hour, minute=minute)
                else:
                    schedule = Schedule.monthly(day=rng.randint(1, 31),
                                                hour=hour, minute=minute)
            after = datetime(rng.randint(2023, 2027), rng.randint(1, 12),
                             rng.randint(1, 28), rng.randint(0, 23),
                             rng.randint(0, 59), rng.randint(0, 59))
            expected = brute_next_run(schedule, after)
            got = schedule.next_run(after)
            self.assertEqual(got, expected,
                             f"{schedule.describe()} after {after}")
            self.assertGreater(got, after)
            cases += 1
        self.assertEqual(cases, 600)

    def test_random_next_runs_chain_matches_brute_force(self):
        rng = random.Random(42)
        for _ in range(60):
            schedule = Schedule.monthly(day=rng.randint(28, 31),
                                        hour=rng.randint(0, 23),
                                        minute=rng.randint(0, 59))
            after = datetime(2024, rng.randint(1, 12), rng.randint(1, 28),
                             rng.randint(0, 23), rng.randint(0, 59))
            runs = schedule.next_runs(after, 6)
            cursor = after
            for run in runs:
                self.assertEqual(run, brute_next_run(schedule, cursor))
                cursor = run


if __name__ == "__main__":
    unittest.main()
