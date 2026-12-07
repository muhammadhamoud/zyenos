"""
Calendar features for the system forecast, per property and day, from the Special days and Special
events mappings (Settings > Mappings): every dated occurrence (detail with effective_from ..
effective_to) of a standard day or event, by category.

Per day:
  sd_<CATEGORY>  1 when a special day of that category falls on it (PUBLIC, RELIGIOUS, SCHOOL, SEASON, ...)
  ev_<CATEGORY>  1 when a special event of that category runs (EXHIBITION, SPORTS, CITY, OTHER, ...)
  sd_code / ev_code  the standard day / event (an integer id, used as a category by the model)
  sd_pos         day number inside a multi-day occurrence (Ramadan day 1..30), 0 outside
  sd_eve / sd_after  the day before / after a public or religious day
  events         number of events running

Categories and codes are the property's own (standard codes are shared across properties when they
come from the same template, so the model learns e.g. EID_FITR once for all of them).
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

# Category codes of data/calendars.py; older long codes (PUBLIC, RELIGIOUS, ...) are read as these.
KNOWN_DAY_CATS = ('PUB', 'REL', 'SCH', 'SEA')
KNOWN_EVENT_CATS = ('EXH', 'SPT', 'CITY', 'OTH')
HOLIDAY_CATS = ('PUB', 'REL')


def _occurrences(model, props):
    from apps.settings.mappings.data.calendars import canonical
    ids = {p.pk: p.resort.upper() for p in props}
    rows = (model.objects.filter(property_id__in=list(ids), is_active=True, effective_from__isnull=False, mapping__isnull=False)
            .values_list('property_id', 'effective_from', 'effective_to', 'mapping__code', 'mapping__group__code'))
    return [(ids[p], f, t or f, canonical(code), canonical(cat or 'OTH', category=True)) for p, f, t, code, cat in rows]


def calendar_frame(props, start, end) -> tuple[pd.DataFrame, list[str]]:
    """One row per (resort, stay_date) from start to end with the calendar features; and the feature names."""
    from apps.settings.mappings.models import SpecialDayDetail, SpecialEventDetail
    days = pd.date_range(start, end, freq='D')
    resorts = [p.resort.upper() for p in props]
    frame = pd.DataFrame([(r, d) for r in resorts for d in days], columns=['resort', 'stay_date'])
    day_occ, ev_occ = _occurrences(SpecialDayDetail, props), _occurrences(SpecialEventDetail, props)
    day_cats = sorted(set(KNOWN_DAY_CATS) | {o[4] for o in day_occ})
    ev_cats = sorted(set(KNOWN_EVENT_CATS) | {o[4] for o in ev_occ})
    codes = {c: i + 1 for i, c in enumerate(sorted({o[3] for o in day_occ} | {o[3] for o in ev_occ}))}
    idx = {(r, d): i for i, (r, d) in enumerate(zip(frame['resort'], frame['stay_date']))}
    n = len(frame)
    cols = {f'sd_{c}': np.zeros(n, np.int8) for c in day_cats}
    cols.update({f'ev_{c}': np.zeros(n, np.int8) for c in ev_cats})
    sd_code, ev_code = np.zeros(n, np.int32), np.zeros(n, np.int32)
    sd_pos, events, holiday = np.zeros(n, np.int16), np.zeros(n, np.int8), np.zeros(n, bool)
    first, last = days[0].date(), days[-1].date()

    def span(f, t):
        d = max(f, first)
        while d <= min(t, last):
            yield d
            d += timedelta(days=1)

    for r, f, t, code, cat in day_occ:
        for d in span(f, t):
            i = idx[(r, pd.Timestamp(d))]
            cols[f'sd_{cat}'][i] = 1
            if not sd_code[i] or cat in HOLIDAY_CATS:     # the holiday wins over a season / school break
                sd_code[i] = codes[code]
            sd_pos[i] = max(sd_pos[i], (d - f).days + 1)
            holiday[i] |= cat in HOLIDAY_CATS and (t - f).days < 7   # a short holiday, not Ramadan
    for r, f, t, code, cat in ev_occ:
        for d in span(f, t):
            i = idx[(r, pd.Timestamp(d))]
            cols[f'ev_{cat}'][i] = 1
            ev_code[i] = ev_code[i] or codes[code]
            events[i] += 1
    for k, v in cols.items():
        frame[k] = v
    frame['sd_code'], frame['ev_code'], frame['sd_pos'], frame['events'] = sd_code, ev_code, sd_pos, events
    # the evening before / the day after a short holiday (per resort: shift within each resort's block)
    h = pd.Series(holiday, index=frame.index)
    g = frame.groupby('resort').cumcount()
    frame['sd_eve'] = (h.shift(-1, fill_value=False) & (g.shift(-1, fill_value=0) > 0)).astype(np.int8)
    frame['sd_after'] = (h.shift(1, fill_value=False) & (g > 0)).astype(np.int8)
    names = list(cols) + ['sd_code', 'ev_code', 'sd_pos', 'events', 'sd_eve', 'sd_after']
    return frame, names
