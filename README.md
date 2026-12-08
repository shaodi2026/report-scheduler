# report-scheduler

定时报表工具：把 CSV / JSON 数据按分组汇总规则生成 Markdown / CSV 报表，并提供每日 / 每周 / 每月调度计划、失败自动重试与运行历史汇总。零依赖，Python 3.11+。

## 使用场景

- 每日销售汇总、每周经营报表、每月对账表：定义一次任务，之后按计划自动生成，不再手工在表格软件里复制粘贴。
- 职场日报 / 周报自动化底座：把团队数据文件（CSV/JSON）定时汇总成可直接粘贴到周报的 Markdown 表格。
- 小团队经营报表定时推送的生成层：本工具负责"算报表 + 记历史"，推送到邮箱 / 群聊可由调用方接在 `Runner` 之外。

## 安装

需要 Python 3.11 或更高版本，无第三方依赖。

```bash
pip install .
```

不安装也可以直接运行：

```bash
PYTHONPATH=src python3 examples/demo.py
```

## 快速开始

```python
from report_scheduler import Aggregation, ReportTask, Schedule, generate_report, parse_csv_text

task = ReportTask(
    name="daily-sales",
    schedule=Schedule.daily(hour=9, minute=0),   # 每天 09:00
    group_by=["region"],
    aggregations=[Aggregation("amount", "sum"), Aggregation("*", "count")],
    source_format="csv",
    output_format="markdown",
    title="Daily Sales Report",
)

rows = parse_csv_text("region,amount\nnorth,120\nsouth,95\n")
print(generate_report(task, rows))
```

调度计划支持三种：

- `Schedule.daily(hour, minute)`：每天固定时刻。
- `Schedule.weekly([0, 2, 4], hour, minute)`：每周指定星期几（周一=0 … 周日=6）。
- `Schedule.monthly(day=31, hour, minute)`：每月指定日期；短月自动钳制到当月最后一天（如 2 月落到 28 日，闰年 29 日）。`Schedule.monthly(month_end=True)` 表示每月最后一天。

`schedule.next_run(after)` 返回 `after` 之后第一个运行时刻（严格大于 `after`），`schedule.next_runs(after, n)` 返回接下来 n 次。

带重试与历史的运行：

```python
from report_scheduler import HistoryStore, RetryPolicy, Runner

runner = Runner(history=HistoryStore("history.json"),
                retry_policy=RetryPolicy(max_attempts=3, interval_seconds=60))
record = runner.run(task, "sales.csv", "out/report.md")
print(record.status, record.attempts)          # success / failed, 实际尝试次数
print(runner.history.summary(task.name))       # 总数、成功率、最近失败等
```

## 示例输出

以下为 `PYTHONPATH=src python3 examples/demo.py` 的真实输出：

```text
== schedule ==
task: daily-sales | daily at 09:00
next runs after 2026-01-15 10:30:
  2026-01-16 09:00
  2026-01-17 09:00
  2026-01-18 09:00

== monthly short-month handling ==
monthly day=31, next run after 2026-02-01: 2026-02-28 09:00

== markdown report ==
# Daily Sales Report

| region | amount_sum | amount_avg | count |
| --- | --- | --- | --- |
| east | 150 | 150 | 1 |
| north | 240 | 80 | 3 |
| south | 155 | 77.5 | 2 |

Rows: 3

== csv report ==
region,amount_sum,amount_avg,count
east,150,150,1
north,240,80,3
south,155,77.5,2

== run with retry on a flaky source ==
status: success
attempts: 3
report file written: True
failing run status: failed
failing run attempts: 3

== history summary ==
total: 2
success: 1
failed: 1
success_rate: 0.5
recent failures: 1
```

## 功能说明

- 报表任务：数据源为 CSV（首行为表头）或 JSON（对象数组）；汇总规则支持按一列或多列分组，聚合函数有 sum / count / avg / max / min；输出格式为 Markdown 表格或 CSV。数值聚合遇到非数值或空值会直接报错，避免悄悄生成错误报表。
- 调度：每日 / 每周（指定星期几）/ 每月（指定日期、月末、短月钳制），均可指定时刻（时:分）。所有时间为本地 naive 时间，时区由调用方决定。
- 运行与重试：每次运行记录开始/结束时间、状态、耗时、尝试次数与错误信息；失败按 `RetryPolicy` 重试（最大次数、重试间隔），重试耗尽标记为 failed 并保留最后一次错误。
- 历史查询：`HistoryStore.summary()` 给出总数、成功/失败数、成功率、最近一次运行、最近失败列表与平均耗时；历史可保存为 JSON 文件并重新加载。

## 限制

- 本工具只负责"计算下次运行时间 + 生成报表 + 记录历史"，不常驻守护进程：需要由 cron、任务队列或自己的轮询脚本按 `next_run` 触发（`Runner.due_tasks` 可辅助轮询排序）。
- 数据源仅 CSV / JSON 文件，不直连数据库或 API（可先由上游导出为 CSV/JSON）。
- 时间为 naive 本地时间，不处理时区与夏令时；跨时区部署请在调用方统一。
- 汇总在内存中完成，适合中小规模数据；超大文件请先分片或改用数据库聚合。
- 重试间隔为固定间隔，不做指数退避。

## 变现对接

本仓库是职场效率服务的开源底座，可在其上提供：

- 日报 / 周报自动化：为团队把数据文件定时汇总为 Markdown 报表，接入现有周报流程。
- 经营报表定时推送：调度 + 重试 + 历史保证"该发的报表一定发、失败了能查"，推送渠道（邮件、群聊机器人）按客户环境对接。

## 路线图

- 指数退避重试与失败告警钩子。
- 更多数据源（Excel 导出、HTTP 接口拉取）与输出格式（HTML）。
- 内置轮询守护模式与错过运行补跑策略。
- 报表模板变量（日期占位、环比列）。

## FAQ

**每月 31 号的任务在 2 月怎么办？**

自动钳制到当月最后一天：平年 2 月 28 日、闰年 2 月 29 日运行，3 月恢复 31 日。如果希望每月都在最后一天运行，用 `Schedule.monthly(month_end=True)`。

**报表生成失败会自动重试吗？**

会。`Runner` 按 `RetryPolicy(max_attempts, interval_seconds)` 重试，间隔只在两次尝试之间等待；全部尝试失败后该次运行标记为 failed，错误信息写入运行历史，可用 `history.summary()` 查看最近失败与成功率。

**支持哪些数据源？**

CSV（首行为表头）与 JSON（对象数组）两种文件格式。数值列在 CSV 中以文本存储即可，聚合时会自动转为数值；非数值或空值会报错而非静默跳过。

**它会自己在后台按时运行吗？**

不会常驻。`schedule.next_run(after)` 精确计算下次运行时刻，配合系统 cron 或自有轮询脚本触发 `Runner.run(...)` 即可；这样部署方式完全由你掌控。

## 测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

测试包含随机对照：随机日期与调度规则与独立逐日扫描参考对照下次运行时间、随机数据与独立参考实现对照汇总结果、重试逻辑用可控失败源验证。

## 许可证

MIT，见 [LICENSE](LICENSE)。
