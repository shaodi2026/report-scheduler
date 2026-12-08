import random
import unittest
from collections import defaultdict

from report_scheduler.generate import (
    aggregate,
    format_value,
    generate_report,
    parse_csv_text,
    parse_json_text,
    render_csv,
    render_markdown,
)
from report_scheduler.schedule import Schedule
from report_scheduler.tasks import Aggregation, ReportTask


def make_task(**kw):
    defaults = dict(
        name="sales",
        schedule=Schedule.daily(9, 0),
        group_by=["region"],
        aggregations=[Aggregation("amount", "sum"), Aggregation("*", "count")],
        output_format="markdown",
    )
    defaults.update(kw)
    return ReportTask(**defaults)


def reference_aggregate(rows, group_by, aggregations):
    """Independent reference aggregation written separately from the library."""
    buckets = defaultdict(list)
    for row in rows:
        buckets[tuple(str(row.get(c, "")) for c in group_by)].append(row)
    out = []
    for key in sorted(buckets):
        members = buckets[key]
        rec = {c: v for c, v in zip(group_by, key)}
        for agg in aggregations:
            if agg.func == "count":
                if agg.column in (None, "*"):
                    rec[agg.output_name] = len(members)
                else:
                    rec[agg.output_name] = sum(
                        1 for r in members if str(r.get(agg.column, "")).strip() != "")
                continue
            nums = [float(r[agg.column]) for r in members]
            if agg.func == "sum":
                rec[agg.output_name] = sum(nums)
            elif agg.func == "avg":
                rec[agg.output_name] = sum(nums) / len(nums)
            elif agg.func == "max":
                rec[agg.output_name] = max(nums)
            elif agg.func == "min":
                rec[agg.output_name] = min(nums)
        out.append(rec)
    return out


class TestParsing(unittest.TestCase):
    def test_parse_csv(self):
        rows = parse_csv_text("region,amount\nnorth,10\nsouth,20\n")
        self.assertEqual(rows, [{"region": "north", "amount": "10"},
                                {"region": "south", "amount": "20"}])

    def test_parse_csv_empty(self):
        self.assertEqual(parse_csv_text(""), [])

    def test_parse_json(self):
        rows = parse_json_text('[{"region": "north", "amount": 10}]')
        self.assertEqual(rows[0]["amount"], 10)

    def test_parse_json_rejects_non_list(self):
        with self.assertRaises(ValueError):
            parse_json_text('{"region": "north"}')
        with self.assertRaises(ValueError):
            parse_json_text('[1, 2]')


class TestAggregate(unittest.TestCase):
    def test_group_sum_and_count(self):
        rows = [
            {"region": "north", "amount": "10"},
            {"region": "north", "amount": "5"},
            {"region": "south", "amount": "7"},
        ]
        got = aggregate(rows, ["region"],
                        [Aggregation("amount", "sum"), Aggregation("*", "count")])
        self.assertEqual(got, [
            {"region": "north", "amount_sum": 15.0, "count": 2},
            {"region": "south", "amount_sum": 7.0, "count": 1},
        ])

    def test_avg_max_min(self):
        rows = [{"g": "a", "v": 10}, {"g": "a", "v": 20}, {"g": "a", "v": 60}]
        got = aggregate(rows, ["g"], [Aggregation("v", "avg"),
                                      Aggregation("v", "max"),
                                      Aggregation("v", "min")])
        self.assertEqual(got[0]["v_avg"], 30.0)
        self.assertEqual(got[0]["v_max"], 60.0)
        self.assertEqual(got[0]["v_min"], 10.0)

    def test_no_group_by_single_group(self):
        rows = [{"v": 1}, {"v": 2}, {"v": 3}]
        got = aggregate(rows, [], [Aggregation("v", "sum")])
        self.assertEqual(got, [{"v_sum": 6.0}])

    def test_multi_column_group(self):
        rows = [
            {"region": "n", "product": "x", "v": 1},
            {"region": "n", "product": "y", "v": 2},
            {"region": "n", "product": "x", "v": 3},
        ]
        got = aggregate(rows, ["region", "product"], [Aggregation("v", "sum")])
        self.assertEqual(got, [
            {"region": "n", "product": "x", "v_sum": 4.0},
            {"region": "n", "product": "y", "v_sum": 2.0},
        ])

    def test_count_named_column_counts_non_empty(self):
        rows = [{"g": "a", "note": "hi"}, {"g": "a", "note": ""},
                {"g": "a", "note": "yo"}]
        got = aggregate(rows, ["g"], [Aggregation("note", "count")])
        self.assertEqual(got[0]["note_count"], 2)

    def test_empty_rows(self):
        self.assertEqual(aggregate([], ["g"], [Aggregation("v", "sum")]), [])

    def test_non_numeric_raises(self):
        with self.assertRaises(ValueError):
            aggregate([{"g": "a", "v": "abc"}], ["g"], [Aggregation("v", "sum")])
        with self.assertRaises(ValueError):
            aggregate([{"g": "a", "v": ""}], ["g"], [Aggregation("v", "sum")])
        with self.assertRaises(ValueError):
            aggregate([{"g": "a"}], ["g"], [Aggregation("v", "sum")])

    def test_missing_group_column_becomes_empty_string(self):
        got = aggregate([{"v": 5}], ["g"], [Aggregation("v", "sum")])
        self.assertEqual(got, [{"g": "", "v_sum": 5.0}])


class TestAggregateRandom(unittest.TestCase):
    def test_random_data_matches_reference(self):
        rng = random.Random(777)
        regions = ["north", "south", "east", "west"]
        products = ["apple", "pear", "plum"]
        aggs = [Aggregation("amount", "sum"), Aggregation("amount", "avg"),
                Aggregation("amount", "max"), Aggregation("amount", "min"),
                Aggregation("*", "count")]
        for trial in range(80):
            n = rng.randint(1, 60)
            rows = []
            for _ in range(n):
                rows.append({
                    "region": rng.choice(regions),
                    "product": rng.choice(products),
                    "amount": str(rng.randint(1, 500)),
                })
            group_by = rng.choice([["region"], ["product"],
                                   ["region", "product"], []])
            got = aggregate(rows, group_by, aggs)
            expected = reference_aggregate(rows, group_by, aggs)
            self.assertEqual(len(got), len(expected), f"trial {trial}")
            for g, e in zip(got, expected):
                self.assertEqual(set(g), set(e))
                for key in e:
                    if isinstance(e[key], float):
                        self.assertAlmostEqual(g[key], e[key], places=9,
                                               msg=f"trial {trial} {key}")
                    else:
                        self.assertEqual(g[key], e[key], f"trial {trial} {key}")


class TestRendering(unittest.TestCase):
    def test_markdown_report(self):
        task = make_task(title="Daily Sales")
        rows = [{"region": "north", "amount": "10"},
                {"region": "south", "amount": "7"}]
        text = generate_report(task, rows)
        self.assertTrue(text.startswith("# Daily Sales\n"))
        self.assertIn("| region | amount_sum | count |", text)
        self.assertIn("| north | 10 | 1 |", text)
        self.assertIn("| south | 7 | 1 |", text)
        self.assertTrue(text.endswith("Rows: 2\n"))

    def test_csv_report(self):
        task = make_task(output_format="csv")
        rows = [{"region": "north", "amount": "10"},
                {"region": "north", "amount": "5"}]
        text = generate_report(task, rows)
        self.assertEqual(text, "region,amount_sum,count\nnorth,15,2\n")

    def test_avg_formatting(self):
        task = make_task(aggregations=[Aggregation("amount", "avg")],
                         output_format="csv")
        rows = [{"region": "a", "amount": "1"}, {"region": "a", "amount": "2"}]
        self.assertEqual(generate_report(task, rows), "region,amount_avg\na,1.5\n")

    def test_format_value(self):
        self.assertEqual(format_value(15.0, "sum"), "15")
        self.assertEqual(format_value(1.5, "avg"), "1.5")
        self.assertEqual(format_value(1 / 3, "avg"), "0.3333")
        self.assertEqual(format_value(3, "count"), "3")
        self.assertEqual(format_value(2.25, "max"), "2.25")

    def test_markdown_escapes_pipe_in_group_value(self):
        task = make_task()
        rows = [{"region": "a|b", "amount": "1"}]
        text = render_markdown(aggregate(rows, task.group_by, task.aggregations), task)
        self.assertIn("a\\|b", text)

    def test_empty_report_still_renders_header(self):
        task = make_task()
        text = generate_report(task, [])
        self.assertIn("| region | amount_sum | count |", text)
        self.assertIn("Rows: 0", text)
        csv_text = render_csv([], make_task(output_format="csv"))
        self.assertEqual(csv_text, "region,amount_sum,count\n")


if __name__ == "__main__":
    unittest.main()
