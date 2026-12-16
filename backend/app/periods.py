"""Date range resolution shared by every analytics endpoint.

A period is inclusive on both ends. The comparison period is the window of equal
length that ends the day before the current period starts.
"""

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Literal

Preset = Literal["today", "7d", "30d", "this_month", "last_month", "custom"]
Granularity = Literal["day", "week", "month"]


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    # First day of a week bucket: 0 = Monday (ISO), 6 = Sunday. The workspace setting.
    week_start: int = field(default=0, compare=False)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "Period":
        prev_end = self.start - timedelta(days=1)
        return replace(self, start=prev_end - timedelta(days=self.days - 1), end=prev_end)


class PeriodError(ValueError):
    pass


MAX_RANGE_DAYS = 731

# "Last N months": from the day after the same date N months ago, through today.
MONTH_PRESETS = {"1m": 1, "3m": 3, "6m": 6, "9m": 9, "12m": 12}


def months_ago(d: date, n: int) -> date:
    """The same day of the month n months earlier, clamped to the end of shorter months."""
    y, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    m += 1
    next_first = date(y + (m == 12), m % 12 + 1, 1)
    return date(y, m, min(d.day, (next_first - timedelta(days=1)).day))


def resolve_period(preset: str, start: date | None, end: date | None, today: date | None = None) -> Period:
    today = today or date.today()
    if preset == "today":
        return Period(today, today)
    if preset == "7d":
        return Period(today - timedelta(days=6), today)
    if preset == "30d":
        return Period(today - timedelta(days=29), today)
    if preset == "this_month":
        return Period(today.replace(day=1), today)
    if preset == "last_month":
        last_day = today.replace(day=1) - timedelta(days=1)
        return Period(last_day.replace(day=1), last_day)
    if preset in MONTH_PRESETS:
        return Period(months_ago(today, MONTH_PRESETS[preset]) + timedelta(days=1), today)
    if preset == "custom":
        if not start or not end:
            raise PeriodError("Custom range requires both start and end dates.")
        if start > today:
            raise PeriodError("The range cannot start in the future.")
        # Days after today have no data yet; counting them as zero would invent a drop.
        end = min(end, today)
        if start > end:
            raise PeriodError("Start date must be on or before end date.")
        if (end - start).days + 1 > MAX_RANGE_DAYS:
            raise PeriodError(f"Custom range cannot exceed {MAX_RANGE_DAYS} days.")
        return Period(start, end)
    raise PeriodError(f"Unknown period preset: {preset}")


def bucket_start(d: date, granularity: Granularity, week_start: int = 0) -> date:
    if granularity == "day":
        return d
    if granularity == "week":
        return d - timedelta(days=(d.weekday() - week_start) % 7)
    return d.replace(day=1)


def iter_buckets(period: Period, granularity: Granularity) -> list[date]:
    """All bucket start dates overlapping the period, so charts have no gaps."""
    seen: list[date] = []
    d = period.start
    while d <= period.end:
        b = bucket_start(d, granularity, period.week_start)
        if not seen or seen[-1] != b:
            seen.append(b)
        d += timedelta(days=1)
    return seen
