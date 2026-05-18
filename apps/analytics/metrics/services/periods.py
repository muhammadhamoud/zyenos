# apps/analytics/services/periods.py

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class PeriodRange:
    period: str
    start_date: date
    end_date: date


def month_start(value: date) -> date:
    return value.replace(day=1)


def month_end(value: date) -> date:
    last_day = calendar.monthrange(value.year, value.month)[1]
    return value.replace(day=last_day)


def resolve_period_range(
    *,
    period: str,
    today: date,
    start_date: date | None = None,
    end_date: date | None = None,
) -> PeriodRange:
    if start_date and end_date:
        return PeriodRange(
            period="CUSTOM",
            start_date=start_date,
            end_date=end_date,
        )

    period = period or "FY"

    if period == "MTD":
        return PeriodRange(period, month_start(today), today)

    if period == "TM":
        return PeriodRange(period, month_start(today), month_end(today))

    if period == "LM":
        first_this_month = month_start(today)
        last_month_end = first_this_month - timedelta(days=1)
        return PeriodRange(period, month_start(last_month_end), month_end(last_month_end))

    if period == "YTD":
        return PeriodRange(period, date(today.year, 1, 1), today)

    if period == "YTG":
        return PeriodRange(period, today, date(today.year, 12, 31))

    if period == "FY":
        return PeriodRange(period, date(today.year, 1, 1), date(today.year, 12, 31))

    if period == "LY":
        return PeriodRange(period, date(today.year - 1, 1, 1), date(today.year - 1, 12, 31))

    if period == "12M":
        return PeriodRange(period, today - timedelta(days=365), today)

    return PeriodRange(period, date(today.year, 1, 1), date(today.year, 12, 31))

