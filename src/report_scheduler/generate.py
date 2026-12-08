"""Data loading, aggregation and report rendering (Markdown / CSV)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .tasks import Aggregation, ReportTask


# -- loading ----------------------------------------------------------------

def parse_csv_text(text: str) -> list[dict]:
    """Parse CSV text with a header row into a list of dicts."""
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return []
    return [dict(row) for row in reader]


def parse_json_text(text: str) -> list[dict]:
    """Parse JSON text: must be a list of objects."""
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("JSON data source must be a list of objects")
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("JSON data source must be a list of objects")
    return data


def load_data(path, source_format: str) -> list[dict]:
    """Load rows from a CSV or JSON file."""
    text = Path(path).read_text(encoding="utf-8")
    if source_format == "csv":
        return parse_csv_text(text)
    if source_format == "json":
        return parse_json_text(text)
    raise ValueError(f"unsupported source_format: {source_format!r}")


# -- aggregation ------------------------------------------------------------

def _to_number(value, column: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"column {column!r}: non-numeric value {value!r}")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "":
        raise ValueError(f"column {column!r}: empty value cannot be aggregated")
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"column {column!r}: non-numeric value {value!r}") from None


def _aggregate_values(values: list[float], func: str):
    if func == "sum":
        return sum(values)
    if func == "avg":
        return sum(values) / len(values)
    if func == "max":
        return max(values)
    if func == "min":
        return min(values)
    raise ValueError(f"unsupported func {func!r}")  # pragma: no cover


def aggregate(rows: list[dict], group_by: list[str],
              aggregations: list[Aggregation]) -> list[dict]:
    """Group ``rows`` by ``group_by`` and apply each aggregation.

    Returns one dict per group, sorted by the group key values (as strings).
    With no ``group_by`` all rows form a single group.  Empty input yields
    an empty list.  Numeric aggregations raise ``ValueError`` on
    non-numeric or empty values so bad data fails loudly instead of
    silently producing a wrong report.
    """
    if not rows:
        return []
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = tuple(str(row.get(col, "")) for col in group_by)
        groups.setdefault(key, []).append(row)

    out: list[dict] = []
    for key in sorted(groups):
        members = groups[key]
        result: dict = {}
        for col, val in zip(group_by, key):
            result[col] = val
        for agg in aggregations:
            if agg.func == "count":
                if agg.column in (None, "*"):
                    result[agg.output_name] = len(members)
                else:
                    result[agg.output_name] = sum(
                        1 for r in members
                        if r.get(agg.column) is not None
                        and str(r.get(agg.column)).strip() != "")
            else:
                values = [_to_number(r.get(agg.column), agg.column) for r in members]
                result[agg.output_name] = _aggregate_values(values, agg.func)
        out.append(result)
    return out


# -- rendering --------------------------------------------------------------

def format_value(value, func: str | None = None) -> str:
    """Format an aggregated value for display.

    Integers (and integral floats for sum/max/min) render without a
    decimal point; averages render with up to 4 decimal places, trailing
    zeros trimmed.
    """
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if func == "avg":
            text = f"{value:.4f}".rstrip("0").rstrip(".")
            return text if text not in ("", "-0") else "0"
        if value.is_integer():
            return str(int(value))
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return text if text not in ("", "-0") else "0"
    return str(value)


def _formatted_row(row: dict, task: ReportTask) -> list[str]:
    cells: list[str] = []
    for col in task.group_by:
        cells.append(str(row.get(col, "")))
    for agg in task.aggregations:
        cells.append(format_value(row.get(agg.output_name), agg.func))
    return cells


def render_markdown(agg_rows: list[dict], task: ReportTask) -> str:
    """Render aggregated rows as a Markdown report with a title and table."""
    lines = [f"# {task.report_title}", ""]
    cols = task.columns()
    lines.append("| " + " | ".join(cols) + " |")
    lines.append("| " + " | ".join("---" for _ in cols) + " |")
    for row in agg_rows:
        cells = [c.replace("|", "\\|") for c in _formatted_row(row, task)]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append(f"Rows: {len(agg_rows)}")
    return "\n".join(lines) + "\n"


def render_csv(agg_rows: list[dict], task: ReportTask) -> str:
    """Render aggregated rows as CSV text (header + one line per group)."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(task.columns())
    for row in agg_rows:
        writer.writerow(_formatted_row(row, task))
    return buf.getvalue()


def generate_report(task: ReportTask, rows: list[dict]) -> str:
    """Aggregate ``rows`` per ``task`` and render in the task's format."""
    agg_rows = aggregate(rows, task.group_by, task.aggregations)
    if task.output_format == "markdown":
        return render_markdown(agg_rows, task)
    if task.output_format == "csv":
        return render_csv(agg_rows, task)
    raise ValueError(f"unsupported output_format: {task.output_format!r}")  # pragma: no cover


def generate_from_file(task: ReportTask, source_path, output_path=None) -> str:
    """Load ``source_path``, generate the report, optionally write it out.

    Returns the report text.
    """
    rows = load_data(source_path, task.source_format)
    text = generate_report(task, rows)
    if output_path is not None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(text, encoding="utf-8")
    return text
