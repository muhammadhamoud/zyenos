# apps/analytics/services/metrics_reader.py

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import connection
from django.db.models import Sum
from apps.core.common.dbvendor import opera_data_available

from apps.analytics.metrics.models import MetricsData


def zero(value) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def safe_divide(numerator, denominator) -> Decimal:
    numerator = zero(numerator)
    denominator = zero(denominator)

    if not denominator:
        return Decimal("0")

    return numerator / denominator


def percent(numerator, denominator) -> Decimal:
    return safe_divide(numerator, denominator) * Decimal("100")


def number(value):
    value = zero(value)

    value = float(value)

    if value.is_integer():
        return int(value)

    return round(value, 2)


_SOURCE_AVAILABLE: bool | None = None


def metrics_source_available() -> bool:
    """True once the reporting view exists. Until then the Metrics page shows an empty state."""
    global _SOURCE_AVAILABLE
    if not opera_data_available():
        return False
    if not _SOURCE_AVAILABLE:  # re-check until found; cheap catalog lookup
        with connection.cursor() as cursor:
            cursor.execute('SELECT to_regclass(%s) IS NOT NULL', [MetricsData._meta.db_table.replace('"."', '.')])
            _SOURCE_AVAILABLE = cursor.fetchone()[0]
    return _SOURCE_AVAILABLE


def get_metrics_queryset(
    *,
    property_ids: list[int],
    start_date: date,
    end_date: date,
):
    if not metrics_source_available():
        return MetricsData.objects.none()
    return MetricsData.objects.filter(
        property_id__in=property_ids,
        reservation_date__range=(start_date, end_date),
    )


def get_metric_totals(
    *,
    property_ids: list[int],
    start_date: date,
    end_date: date,
):
    return get_metrics_queryset(
        property_ids=property_ids,
        start_date=start_date,
        end_date=end_date,
    ).aggregate(
        cy_nights=Sum("cy_nights"),
        cy_revenue=Sum("cy_revenue"),
        cy_capacity=Sum("cy_capacity"),

        ly_nights=Sum("ly_nights"),
        ly_revenue=Sum("ly_revenue"),
        ly_capacity=Sum("ly_capacity"),

        st_nights=Sum("st_nights"),
        st_revenue=Sum("st_revenue"),
        st_capacity=Sum("st_capacity"),

        bd_nights=Sum("bd_nights"),
        bd_revenue=Sum("bd_revenue"),
        bd_capacity=Sum("bd_capacity"),

        fc_nights=Sum("fc_nights"),
        fc_revenue=Sum("fc_revenue"),
        fc_capacity=Sum("fc_capacity"),
    )


def build_metric_set(
    *,
    prefix: str,
    totals: dict,
) -> dict:
    nights = zero(totals.get(f"{prefix}_nights"))
    revenue = zero(totals.get(f"{prefix}_revenue"))
    capacity = zero(totals.get(f"{prefix}_capacity"))

    return {
        "nights": nights,
        "revenue": revenue,
        "capacity": capacity,
        "occupancy": percent(nights, capacity),
        "adr": safe_divide(revenue, nights),
        "revpar": safe_divide(revenue, capacity),
    }


def build_dashboard_groups(
    *,
    property_ids: list[int],
    start_date: date,
    end_date: date,
):
    totals = get_metric_totals(
        property_ids=property_ids,
        start_date=start_date,
        end_date=end_date,
    )

    cy = build_metric_set(prefix="cy", totals=totals)
    ly = build_metric_set(prefix="ly", totals=totals)
    st = build_metric_set(prefix="st", totals=totals)
    bd = build_metric_set(prefix="bd", totals=totals)
    fc = build_metric_set(prefix="fc", totals=totals)

    return [
        {
            "key": "performance",
            "label": "Performance",
            "cards": [
                {
                    "card_key": "room_revenue",
                    "card_title": "Room Revenue",
                    "icon_svg": "revenue",
                    "options": [
                        {
                            "key": "revenue",
                            "label": "Revenue",
                            "unit": "currency",
                            "total": number(cy["revenue"]),
                            "budget": number(bd["revenue"]),
                            "forecast": number(fc["revenue"]),
                            "same_time_last_year": number(st["revenue"]),
                            "last_year_actual": number(ly["revenue"]),
                        },
                        {
                            "key": "revpar",
                            "label": "RevPAR",
                            "unit": "currency",
                            "total": number(cy["revpar"]),
                            "budget": number(bd["revpar"]),
                            "forecast": number(fc["revpar"]),
                            "same_time_last_year": number(st["revpar"]),
                            "last_year_actual": number(ly["revpar"]),
                        },
                    ],
                },
                {
                    "card_key": "business_volume",
                    "card_title": "Business Volume",
                    "icon_svg": "volume",
                    "options": [
                        {
                            "key": "occupancy",
                            "label": "Occupancy",
                            "unit": "percent",
                            "total": number(cy["occupancy"]),
                            "budget": number(bd["occupancy"]),
                            "forecast": number(fc["occupancy"]),
                            "same_time_last_year": number(st["occupancy"]),
                            "last_year_actual": number(ly["occupancy"]),
                        },
                        {
                            "key": "nights",
                            "label": "Nights",
                            "unit": "count",
                            "total": number(cy["nights"]),
                            "budget": number(bd["nights"]),
                            "forecast": number(fc["nights"]),
                            "same_time_last_year": number(st["nights"]),
                            "last_year_actual": number(ly["nights"]),
                        },
                        # {
                        #     "key": "capacity",
                        #     "label": "Capacity",
                        #     "unit": "count",
                        #     "total": number(cy["capacity"]),
                        #     "budget": number(bd["capacity"]),
                        #     "forecast": number(fc["capacity"]),
                        #     "same_time_last_year": number(st["capacity"]),
                        #     "last_year_actual": number(ly["capacity"]),
                        # },
                    ],
                },
                {
                    "card_key": "room_rate",
                    "card_title": "Room Rate",
                    "icon_svg": "rate",
                    "options": [
                        {
                            "key": "adr",
                            "label": "Average Rate",
                            "unit": "currency",
                            "total": number(cy["adr"]),
                            "budget": number(bd["adr"]),
                            "forecast": number(fc["adr"]),
                            "same_time_last_year": number(st["adr"]),
                            "last_year_actual": number(ly["adr"]),
                        },
                    ],
                },
            ],
        }
    ]



# apps/analytics/services/metrics_reader.py

def build_daily_metric_set(row: dict, prefix: str) -> dict:
    nights = zero(row.get(f"{prefix}_nights"))
    revenue = zero(row.get(f"{prefix}_revenue"))
    capacity = zero(row.get(f"{prefix}_capacity"))

    return {
        "nights": nights,
        "revenue": revenue,
        "capacity": capacity,
        "occupancy": percent(nights, capacity),
        "adr": safe_divide(revenue, nights),
        "revpar": safe_divide(revenue, capacity),
    }


def build_chart_data(
    *,
    property_ids: list[int],
    start_date: date,
    end_date: date,
):
    rows = (
        get_metrics_queryset(
            property_ids=property_ids,
            start_date=start_date,
            end_date=end_date,
        )
        .values("reservation_date")
        .annotate(
            cy_nights=Sum("cy_nights"),
            cy_revenue=Sum("cy_revenue"),
            cy_capacity=Sum("cy_capacity"),

            ly_nights=Sum("ly_nights"),
            ly_revenue=Sum("ly_revenue"),
            ly_capacity=Sum("ly_capacity"),

            st_nights=Sum("st_nights"),
            st_revenue=Sum("st_revenue"),
            st_capacity=Sum("st_capacity"),

            bd_nights=Sum("bd_nights"),
            bd_revenue=Sum("bd_revenue"),
            bd_capacity=Sum("bd_capacity"),

            fc_nights=Sum("fc_nights"),
            fc_revenue=Sum("fc_revenue"),
            fc_capacity=Sum("fc_capacity"),
        )
        .order_by("reservation_date")
    )

    categories = []

    series = {
        "occupancy": [],
        "revenue": [],
        "adr": [],
        "revpar": [],
        "same_time_last_year": [],
        "budget": [],
        "forecast": [],
    }

    for row in rows:
        categories.append(row["reservation_date"].isoformat())

        cy = build_daily_metric_set(row, "cy")
        st = build_daily_metric_set(row, "st")
        bd = build_daily_metric_set(row, "bd")
        fc = build_daily_metric_set(row, "fc")

        series["occupancy"].append(number(cy["occupancy"]))
        series["revenue"].append(number(cy["revenue"]))
        series["adr"].append(number(cy["adr"]))
        series["revpar"].append(number(cy["revpar"]))

        # These are default comparison lines.
        # You can switch them to revenue/ADR/RevPAR later depending on active metric.
        series["same_time_last_year"].append(number(st["occupancy"]))
        series["budget"].append(number(bd["occupancy"]))
        series["forecast"].append(number(fc["occupancy"]))

    return {
        "categories": categories,
        "series": series,
    }