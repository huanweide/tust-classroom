"""每日刷新编排：覆盖式重抓指定日期，并做完整性校验

和 runner 的「断点续传」刻意相反：
    - 续传模式：某天已有数据就整天跳过，适合首次大范围补爬；
    - 本模块：每次都要重抓今天起的 N 天（resume=False），因为课表可能临时调整。
      不删除历史数据，不碰 N 天以外的日期。

每日任务只做两件事：
    1. 刷新今天起未来 N 天（覆盖旧值）
    2. 逐日校验行数，异常（登录失效/接口变更）时返回失败，绝不拿着残缺数据去导出
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from .adapter import SchoolAdapter
from .runner import CrawlRunner, RunOptions
from .store import RoomStore


@dataclass
class RefreshReport:
    """一次刷新的结果；ok=False 时调用方不得导出或发布"""

    dates: List[str] = field(default_factory=list)
    per_day: Dict[str, int] = field(default_factory=dict)
    bad_days: List[Tuple[str, int]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    rows_written: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors and not self.bad_days


def planned_dates(days: int, today: Optional[Union[date, datetime]] = None) -> List[str]:
    """今天起未来 N 天的日期字符串（含今天）"""
    if days < 1:
        raise ValueError("days must be >= 1")
    if today is None:
        base = datetime.now().date()
    elif isinstance(today, datetime):
        base = today.date()
    else:
        base = today
    return [(base + timedelta(days=i)).isoformat() for i in range(days)]


def refresh_days(
    adapter: SchoolAdapter,
    store: RoomStore,
    page: Any,
    days: int = 7,
    *,
    building_gap: float = 0.3,
    period_gap: float = 0.0,
    min_rows_per_day: int = 50,
    today: Optional[Union[date, datetime]] = None,
    log: Callable[[str], None] = print,
) -> RefreshReport:
    """覆盖式刷新今天起未来 N 天并校验。已有日期也会重抓，其他日期不动。"""
    dates = planned_dates(days, today)
    options = RunOptions(
        day_offsets=list(range(len(dates))),
        resume=False,
        clear_before_today=False,
        building_gap=building_gap,
        period_gap=period_gap,
    )
    crawl_report = CrawlRunner(adapter, store, log=log).run(page, options)
    per_day = {d: store.count_date(d) for d in dates}
    bad_days = [(d, n) for d, n in per_day.items() if n < min_rows_per_day]
    return RefreshReport(
        dates=dates,
        per_day=per_day,
        bad_days=bad_days,
        errors=list(crawl_report.errors),
        rows_written=crawl_report.total_rows,
    )
