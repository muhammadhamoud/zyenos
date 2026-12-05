"""
Booking history for the system forecast, rebuilt from the reservations (read-only).

`load_bookings(resorts)` returns one row per (resort, stay date, market code, booking lead, cancel
lead) with the room nights and room revenue it planned and the nights and revenue it finally gave:

    b  = stay date - booking date (insert_date), at least 0
    c  = stay date - cancellation date for a cancelled reservation; NEVER (-10**6) when not cancelled,
         NOT_HELD (10**6) when cancelled with no date (never counted)

A row is *on the books* at lead L (as of the evening of stay date - L) when b >= L and c < L.
Planned nights: the night's room_nights, or 1 for a night of a cancelled / no-show reservation that
held a room (day_offset < nights and a share of the rate). Final (actual) nights: room_nights.

The same rule gives the history (any as-of date) and today's on the books, so the forecast learns
and predicts on one definition. Market codes become standard segments through the property's
segmentation mapping (`segment_map`); unmapped codes are kept apart as UNMAPPED.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from django.db import connection
from apps.core.common.dbvendor import opera_data_available

NEVER, NOT_HELD = -10 ** 6, 10 ** 6
UNMAPPED = '_UNMAPPED'

_SQL = """
SELECT d.resort, d.stay_date, coalesce(nullif(trim(d.market_code), ''), '?') AS mc,
       greatest(d.stay_date - r.insert_date::date, 0) AS b,
       CASE WHEN r.resv_status <> 'CANCELLED' THEN %s
            WHEN r.cancellation_date IS NULL THEN %s
            ELSE d.stay_date - r.cancellation_date::date END AS c,
       sum(CASE WHEN d.room_nights > 0 THEN d.room_nights
                WHEN r.resv_status IN ('CANCELLED', 'NO SHOW') AND d.day_offset < r.nights
                     AND coalesce(d.share_amount, 0) <> 0 THEN 1 ELSE 0 END)::float8 AS n,
       sum(CASE WHEN d.room_nights > 0 THEN coalesce(d.room_revenue, 0)
                WHEN r.resv_status IN ('CANCELLED', 'NO SHOW') AND d.day_offset < r.nights
                     AND coalesce(d.share_amount, 0) <> 0 THEN coalesce(d.share_amount, d.rate_amount, 0) ELSE 0 END)::float8 AS rev,
       sum(greatest(coalesce(d.room_nights, 0), 0))::float8 AS an,
       sum(CASE WHEN d.room_nights > 0 THEN coalesce(d.room_revenue, 0) ELSE 0 END)::float8 AS arev
  FROM reservation.reservation_daily d
  JOIN reservation.reservations r ON r.resort = d.resort AND r.resv_name_id = d.resv_name_id
 WHERE d.resort = ANY(%s) AND r.insert_date IS NOT NULL AND coalesce(r.resv_status, '') <> 'PROSPECT'
 GROUP BY 1, 2, 3, 4, 5
"""


def load_bookings(resorts: list[str]) -> pd.DataFrame:
    rows = []
    if opera_data_available():
        with connection.cursor() as cur:
            cur.execute(_SQL, [NEVER, NOT_HELD, [r.upper() for r in resorts]])
            rows = cur.fetchall()
    df = pd.DataFrame(rows, columns=['resort', 'stay_date', 'mc', 'b', 'c', 'n', 'rev', 'an', 'arev'])
    if df.empty:
        return df
    df['stay_date'] = pd.to_datetime(df['stay_date'])
    df['b'] = df['b'].astype(np.int32)
    df['c'] = df['c'].astype(np.int64)
    return df


def loaded_resorts() -> set[str]:
    """Resorts with reservations loaded (in capitals)."""
    if not opera_data_available():
        return set()
    with connection.cursor() as cur:
        cur.execute('SELECT DISTINCT upper(resort) FROM reservation.reservations WHERE resort IS NOT NULL')
        return {r for (r,) in cur.fetchall()}


def data_dates(resorts: list[str]) -> dict[str, date]:
    """{RESORT: last business date loaded} (dashboard.property_status.data_as_of), else the latest booking."""
    out = {}
    if not opera_data_available():
        return out
    with connection.cursor() as cur:
        try:
            cur.execute('SELECT resort, data_as_of FROM dashboard.property_status WHERE resort = ANY(%s)', [resorts])
            out = {r: d for r, d in cur.fetchall() if d}
        except Exception:  # noqa: BLE001 - view missing: fall back below
            pass
        missing = [r for r in resorts if r not in out]
        if missing:
            cur.execute('SELECT resort, max(insert_date)::date FROM reservation.reservations WHERE resort = ANY(%s) GROUP BY 1', [missing])
            out.update({r: d for r, d in cur.fetchall() if d})
    return out


def capacity(resorts: list[str]) -> tuple[pd.DataFrame, dict[str, float]]:
    """Rooms available per resort and stay date (dashboard.property_daily); latest rooms for dates without."""
    if not opera_data_available():
        return pd.DataFrame({'resort': [], 'stay_date': pd.to_datetime([]), 'capacity': []}), {}
    with connection.cursor() as cur:
        try:
            cur.execute('SELECT resort, stay_date, capacity FROM dashboard.property_daily WHERE resort = ANY(%s)', [resorts])
            rows = cur.fetchall()
        except Exception:  # noqa: BLE001
            rows = []
        try:
            cur.execute('SELECT resort, total_rooms FROM dashboard.property_status WHERE resort = ANY(%s)', [resorts])
            rooms = {r: float(n or 0) for r, n in cur.fetchall()}
        except Exception:  # noqa: BLE001
            rooms = {}
    df = pd.DataFrame(rows, columns=['resort', 'stay_date', 'capacity'])
    df['stay_date'] = pd.to_datetime(df['stay_date'])
    df['capacity'] = df['capacity'].astype(float)
    return df, rooms


def segment_map(props) -> dict[str, dict[str, tuple[int, str]]]:
    """{RESORT: {market code: (SegmentMapping id, standard code)}} from the segmentation mapping."""
    from apps.settings.mappings.models import SegmentDetail
    out: dict[str, dict] = {}
    by_id = {p.pk: p.resort.upper() for p in props}
    for pid, code, mid, mcode in (SegmentDetail.objects.filter(property_id__in=list(by_id), mapping__isnull=False)
                                  .values_list('property_id', 'code', 'mapping_id', 'mapping__code')):
        out.setdefault(by_id[pid], {})[code.upper()] = (mid, mcode.upper())
    return out


OTHER = '_OTHER'


def by_market_code(df: pd.DataFrame, min_share: float = 0.005) -> pd.DataFrame:
    """The forecast's unit: the market code (`seg`). Codes with less than `min_share` of the property's
    room nights over the last year of stays are put together as _OTHER. Standard segments are a roll-up
    of market codes (segment_of), so the forecast holds when the segmentation mapping changes."""
    if df.empty:
        df['seg'] = []
        return df
    df = df.assign(seg=df['mc'].str.upper())
    last = df.groupby('resort')['stay_date'].transform('max')
    recent = df[df['stay_date'] > last - pd.Timedelta(days=730)]
    vol = recent.groupby(['resort', 'seg'])['n'].sum()
    share = vol / vol.groupby(level=0).transform('sum')
    keep = set(share[share >= min_share].index)
    df['seg'] = [s if (r, s) in keep else OTHER for r, s in zip(df['resort'], df['seg'])]
    return df.groupby(['resort', 'seg', 'stay_date', 'b', 'c'], as_index=False, observed=True)[['n', 'rev', 'an', 'arev']].sum()


def segment_of(resort: str, market_code: str, seg_map) -> tuple[int | None, str]:
    """(SegmentMapping id, standard code) of a market code; (None, UNMAPPED) when not mapped or _OTHER."""
    return seg_map.get(resort.upper(), {}).get((market_code or '').upper(), (None, UNMAPPED))


def add_segments(df: pd.DataFrame, seg_map) -> pd.DataFrame:
    """Add `seg` (standard code, or UNMAPPED) and aggregate the market codes away."""
    if df.empty:
        df['seg'] = []
        return df
    keys = pd.DataFrame([(r, mc, s[1]) for r, m in seg_map.items() for mc, s in m.items()], columns=['resort', 'mc', 'seg'])
    df = df.assign(mc=df['mc'].str.upper()).merge(keys, on=['resort', 'mc'], how='left')
    df['seg'] = df['seg'].fillna(UNMAPPED)
    return (df.groupby(['resort', 'seg', 'stay_date', 'b', 'c'], as_index=False, observed=True)[['n', 'rev', 'an', 'arev']].sum())


def actuals(resort: str, start: date, end: date, seg_map=None) -> pd.DataFrame:
    """Actual nights and room revenue per day and standard segment code (or market code, without seg_map)
    for stays start..end."""
    rows = []
    with connection.cursor() as cur:
        if opera_data_available():
            cur.execute("""SELECT stay_date, coalesce(nullif(trim(market_code), ''), '?'), sum(greatest(coalesce(room_nights, 0), 0))::float8,
                              sum(CASE WHEN room_nights > 0 THEN coalesce(room_revenue, 0) ELSE 0 END)::float8
                         FROM reservation.reservation_daily WHERE resort = %s AND stay_date BETWEEN %s AND %s GROUP BY 1, 2""",
                    [resort.upper(), start, end])
            rows = cur.fetchall()
    m = (seg_map or {}).get(resort.upper(), {})
    key = (lambda mc: m.get(mc.upper(), (None, UNMAPPED))[1]) if seg_map is not None else (lambda mc: mc.upper())
    df = pd.DataFrame([(d, key(mc), n, r) for d, mc, n, r in rows],
                      columns=['stay_date', 'seg', 'nights', 'revenue'])
    return df.groupby(['stay_date', 'seg'], as_index=False)[['nights', 'revenue']].sum()
