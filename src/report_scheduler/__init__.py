"""report-scheduler: scheduled report generation with retries and history.

Zero dependencies, Python 3.11+.
"""

from .generate import (
    aggregate,
    format_value,
    generate_from_file,
    generate_report,
    load_data,
    parse_csv_text,
    parse_json_text,
    render_csv,
    render_markdown,
)
from .history import HistoryStore, RunRecord
from .runner import RetryPolicy, Runner
from .schedule import Schedule
from .tasks import Aggregation, ReportTask

__version__ = "0.1.0"

__all__ = [
    "Aggregation",
    "HistoryStore",
    "ReportTask",
    "RetryPolicy",
    "RunRecord",
    "Runner",
    "Schedule",
    "aggregate",
    "format_value",
    "generate_from_file",
    "generate_report",
    "load_data",
    "parse_csv_text",
    "parse_json_text",
    "render_csv",
    "render_markdown",
    "__version__",
]
