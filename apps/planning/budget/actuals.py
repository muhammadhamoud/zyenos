"""
Actual update (BudgetVersion kind `actual`): adjustments to the past actuals, as versions like a budget (draft,
approval, active version in force, editor, template, database), with tighter rules:

- only the four extra lines: service charges, adjustment, rebate and hedge (signed amounts, no room nights);
  adjusting actuals by segment comes later (fetched from the system);
- by month only (no daily phasing, no day view, monthly template);
- only months that have started: last year and this year up to the current month (`open_month`); a future month
  has no actual to adjust;
- loaded into `dashboard.actual_adjustment` (same columns as dashboard.budget), for Power BI to add to the actuals.

The checks live here and are called by services (editor), loading (file) and views (years, phasing, template).
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from apps.planning.budget.models import BudgetLine, BudgetVersion

L = BudgetLine.LineType
KIND = BudgetVersion.Kind.ACTUAL
LINE_TYPES = (L.SERVICE_CHARGE, L.ADJUSTMENT, L.REBATE, L.HEDGE)


def is_actual(kind_or_version) -> bool:
    return getattr(kind_or_version, 'kind', kind_or_version) == KIND


def years() -> list[int]:
    """Years with actuals to adjust: last year and this year."""
    this = timezone.localdate().year
    return [this - 1, this]


def open_month(year: int, month: int) -> bool:
    """The month has started, so it has actuals (this month included)."""
    return date(year, month, 1) <= timezone.localdate().replace(day=1)


def open_months(year: int) -> list[bool]:
    return [open_month(year, m) for m in range(1, 13)]


def refusal(line_type: str, period: date | None = None, day: bool = False) -> str | None:
    """Why this cell or row cannot go into an actual update; None when it can."""
    if line_type not in LINE_TYPES:
        return 'An actual update holds service charges, adjustment, rebate and hedge only.'
    if day:
        return 'An actual update is by month: change the month.'
    if period is not None and not open_month(period.year, period.month):
        return f'{period:%b %Y} has not started yet: an actual update only changes months with actuals.'
    return None
