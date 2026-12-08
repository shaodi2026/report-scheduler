import unittest

from report_scheduler.schedule import Schedule
from report_scheduler.tasks import Aggregation, ReportTask


class TestAggregation(unittest.TestCase):
    def test_output_names(self):
        self.assertEqual(Aggregation("amount", "sum").output_name, "amount_sum")
        self.assertEqual(Aggregation("*", "count").output_name, "count")
        self.assertEqual(Aggregation(None, "count").output_name, "count")
        self.assertEqual(Aggregation("note", "count").output_name, "note_count")

    def test_invalid_func(self):
        with self.assertRaises(ValueError):
            Aggregation("amount", "median")

    def test_numeric_func_needs_column(self):
        with self.assertRaises(ValueError):
            Aggregation(None, "sum")
        with self.assertRaises(ValueError):
            Aggregation("", "avg")


class TestReportTask(unittest.TestCase):
    def _kwargs(self, **kw):
        base = dict(name="t", schedule=Schedule.daily(),
                    aggregations=[Aggregation("*", "count")])
        base.update(kw)
        return base

    def test_defaults(self):
        task = ReportTask(**self._kwargs())
        self.assertEqual(task.source_format, "csv")
        self.assertEqual(task.output_format, "markdown")
        self.assertEqual(task.report_title, "t")
        self.assertEqual(task.columns(), ["count"])

    def test_title_override_and_columns(self):
        task = ReportTask(**self._kwargs(
            title="My Report", group_by=["region"],
            aggregations=[Aggregation("amount", "sum")]))
        self.assertEqual(task.report_title, "My Report")
        self.assertEqual(task.columns(), ["region", "amount_sum"])

    def test_validation(self):
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(name=""))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(name="   "))
        with self.assertRaises(TypeError):
            ReportTask(**self._kwargs(schedule="daily"))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(source_format="xml"))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(output_format="pdf"))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(aggregations=[]))
        with self.assertRaises(TypeError):
            ReportTask(**self._kwargs(aggregations=["sum"]))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(group_by=[""]))
        with self.assertRaises(ValueError):
            ReportTask(**self._kwargs(aggregations=[
                Aggregation("amount", "sum"), Aggregation("amount", "sum")]))


if __name__ == "__main__":
    unittest.main()
