"""Report task definitions: data source, aggregation rules, output format."""

from __future__ import annotations

from dataclasses import dataclass, field

from .schedule import Schedule

SOURCE_FORMATS = ("csv", "json")
OUTPUT_FORMATS = ("markdown", "csv")
AGG_FUNCS = ("sum", "count", "avg", "max", "min")


@dataclass(frozen=True)
class Aggregation:
    """One aggregation over a column, e.g. ``Aggregation("amount", "sum")``.

    ``count`` counts rows in the group; use column ``"*"`` (or ``None``) to
    count all rows, or a real column name to count its non-empty values.
    """

    column: str | None
    func: str

    def __post_init__(self) -> None:
        if self.func not in AGG_FUNCS:
            raise ValueError(f"func must be one of {AGG_FUNCS}, got {self.func!r}")
        if self.func != "count" and not self.column:
            raise ValueError(f"{self.func} aggregation needs a column name")

    @property
    def output_name(self) -> str:
        if self.func == "count" and self.column in (None, "*"):
            return "count"
        return f"{self.column}_{self.func}"


@dataclass
class ReportTask:
    """A complete report definition."""

    name: str
    schedule: Schedule
    group_by: list[str] = field(default_factory=list)
    aggregations: list[Aggregation] = field(default_factory=list)
    source_format: str = "csv"
    output_format: str = "markdown"
    title: str | None = None

    def __post_init__(self) -> None:
        if not self.name or not str(self.name).strip():
            raise ValueError("task name must be non-empty")
        if not isinstance(self.schedule, Schedule):
            raise TypeError("schedule must be a Schedule")
        if self.source_format not in SOURCE_FORMATS:
            raise ValueError(
                f"source_format must be one of {SOURCE_FORMATS}, got {self.source_format!r}")
        if self.output_format not in OUTPUT_FORMATS:
            raise ValueError(
                f"output_format must be one of {OUTPUT_FORMATS}, got {self.output_format!r}")
        if not self.aggregations:
            raise ValueError("task needs at least one aggregation")
        for agg in self.aggregations:
            if not isinstance(agg, Aggregation):
                raise TypeError("aggregations must be Aggregation instances")
        for col in self.group_by:
            if not isinstance(col, str) or not col:
                raise ValueError("group_by entries must be non-empty strings")
        names = [a.output_name for a in self.aggregations]
        if len(names) != len(set(names)):
            raise ValueError(f"duplicate aggregation output names: {names}")

    @property
    def report_title(self) -> str:
        return self.title or self.name

    def columns(self) -> list[str]:
        """Output column names: group keys first, then aggregations."""
        return list(self.group_by) + [a.output_name for a in self.aggregations]
