"""
Built-in defaults for the two calendars the system forecast uses: special days and special events.

    Category  ->  standard day / event  ->  dated occurrence (detail with effective_from .. effective_to)

The dates below are a starting point for UAE (Dubai) properties, 2024 to 2028. Islamic holidays
follow the moon sighting, so their dates are ESTIMATES (marked `estimated` in the detail's metadata
and notes); event dates of future years repeat the usual week and are estimates too. Check and
correct them on the Mappings pages (Special days, Special events): the forecast uses what is there.
"""

from __future__ import annotations

from datetime import date, timedelta


def _rows(structure):
    return [
        {'group_code': group_code, 'group_name': group_name, 'mapping_code': code, 'mapping_name': name}
        for (group_code, group_name), codes in structure
        for code, name in codes
    ]


SPECIAL_DAY_STRUCTURE = [
    (('PUBLIC', 'Public holidays'), [
        ('NEW_YEAR', "New Year's Day"), ('COMMEMORATION', 'Commemoration Day'), ('NATIONAL_DAY', 'National Day'),
    ]),
    (('RELIGIOUS', 'Religious'), [
        ('RAMADAN', 'Ramadan'), ('EID_FITR', 'Eid al-Fitr'), ('ARAFAT', 'Arafat Day'), ('EID_ADHA', 'Eid al-Adha'),
        ('HIJRI_NEW_YEAR', 'Islamic New Year'), ('PROPHET_BIRTHDAY', "Prophet's Birthday"), ('CHRISTMAS', 'Christmas'),
        ('EASTER', 'Easter'),
    ]),
    (('SCHOOL', 'School holidays'), [
        ('SCHOOL_WINTER', 'Winter school break'), ('SCHOOL_SPRING', 'Spring school break'), ('SCHOOL_SUMMER', 'Summer school break'),
    ]),
    (('SEASON', 'Seasons'), [
        ('FESTIVE', 'Festive season (Christmas to New Year)'), ('SUMMER_LOW', 'Summer low season'),
    ]),
    # Not learned from: the forecast leaves these dates out of training, last year and the pickup windows.
    # A future CLOSURE gets no pickup (the forecast stays at what is on the books).
    (('DISRUPTION', 'Disruptions (left out of learning)'), [
        ('CLOSURE', 'Closure / renovation'), ('DISRUPTION', 'Market disruption'),
    ]),
]

SPECIAL_EVENT_STRUCTURE = [
    (('EXHIBITION', 'Exhibitions & conferences'), [
        ('GITEX', 'GITEX Global'), ('GULFOOD', 'Gulfood'), ('ARAB_HEALTH', 'Arab Health / World Health Expo'),
        ('ATM', 'Arabian Travel Market'), ('BIG5', 'Big 5 Global'), ('AIRSHOW', 'Dubai Airshow'),
    ]),
    (('SPORTS', 'Sports'), [
        ('WORLD_CUP_RACE', 'Dubai World Cup (racing)'), ('ABU_DHABI_GP', 'Abu Dhabi Grand Prix'), ('DUBAI_SEVENS', 'Dubai Sevens (rugby)'),
    ]),
    (('CITY', 'City events'), [
        ('DSF', 'Dubai Shopping Festival'),
    ]),
    (('OTHER', 'Other'), [
        ('CONCERT', 'Concert / entertainment'), ('OTHER', 'Other event'),
    ]),
]


def get_default_special_day_structure():
    return _rows(SPECIAL_DAY_STRUCTURE)


def get_default_special_event_structure():
    return _rows(SPECIAL_EVENT_STRUCTURE)


D = date

# Islamic calendar (estimated; moon sighting decides): Ramadan start, Eid al-Fitr, Eid al-Adha, Hijri new year, Prophet's birthday
_ISLAMIC = {
    2024: (D(2024, 3, 11), D(2024, 4, 10), D(2024, 6, 16), D(2024, 7, 7), D(2024, 9, 15)),
    2025: (D(2025, 3, 1), D(2025, 3, 30), D(2025, 6, 6), D(2025, 6, 26), D(2025, 9, 4)),
    2026: (D(2026, 2, 18), D(2026, 3, 20), D(2026, 5, 27), D(2026, 6, 16), D(2026, 8, 25)),
    2027: (D(2027, 2, 8), D(2027, 3, 10), D(2027, 5, 16), D(2027, 6, 6), D(2027, 8, 14)),
    2028: (D(2028, 1, 28), D(2028, 2, 27), D(2028, 5, 5), D(2028, 5, 25), D(2028, 8, 3)),
}
_EASTER = {2024: D(2024, 3, 31), 2025: D(2025, 4, 20), 2026: D(2026, 4, 5), 2027: D(2027, 3, 28), 2028: D(2028, 4, 16)}

# events: {code: {year: (first day, last day)}}; years not listed repeat the last known week (estimated)
_EVENTS = {
    'GITEX': {2024: (D(2024, 10, 14), D(2024, 10, 18)), 2025: (D(2025, 10, 13), D(2025, 10, 17))},
    'GULFOOD': {2024: (D(2024, 2, 19), D(2024, 2, 23)), 2025: (D(2025, 2, 17), D(2025, 2, 21)), 2026: (D(2026, 1, 26), D(2026, 1, 30))},
    'ARAB_HEALTH': {2024: (D(2024, 1, 29), D(2024, 2, 1)), 2025: (D(2025, 1, 27), D(2025, 1, 30)), 2026: (D(2026, 2, 9), D(2026, 2, 12))},
    'ATM': {2024: (D(2024, 5, 6), D(2024, 5, 9)), 2025: (D(2025, 4, 28), D(2025, 5, 1))},
    'BIG5': {2024: (D(2024, 11, 26), D(2024, 11, 29)), 2025: (D(2025, 11, 24), D(2025, 11, 27))},
    'AIRSHOW': {2025: (D(2025, 11, 17), D(2025, 11, 21)), 2027: (D(2027, 11, 15), D(2027, 11, 19))},   # odd years
    'WORLD_CUP_RACE': {2024: (D(2024, 3, 30), D(2024, 3, 30)), 2025: (D(2025, 4, 5), D(2025, 4, 5))},
    'ABU_DHABI_GP': {2024: (D(2024, 12, 6), D(2024, 12, 8)), 2025: (D(2025, 12, 5), D(2025, 12, 7))},
    'DUBAI_SEVENS': {2024: (D(2024, 11, 30), D(2024, 12, 1)), 2025: (D(2025, 11, 29), D(2025, 11, 30))},
    'DSF': {2024: (D(2023, 12, 8), D(2024, 1, 14)), 2025: (D(2024, 12, 6), D(2025, 1, 12)), 2026: (D(2025, 12, 5), D(2026, 1, 11))},
}
_KNOWN = {  # dates published by the organizers at the time of writing; the others are estimates
    ('GITEX', 2024), ('GITEX', 2025), ('GULFOOD', 2024), ('GULFOOD', 2025), ('ARAB_HEALTH', 2024), ('ARAB_HEALTH', 2025),
    ('ATM', 2024), ('ATM', 2025), ('BIG5', 2024), ('AIRSHOW', 2025), ('WORLD_CUP_RACE', 2024), ('WORLD_CUP_RACE', 2025),
    ('ABU_DHABI_GP', 2024), ('ABU_DHABI_GP', 2025), ('DUBAI_SEVENS', 2024), ('DSF', 2024), ('DSF', 2025),
}
YEARS = range(2024, 2029)


def _same_week(day: date, year: int) -> date:
    """The same weekday, in the same week, of another year."""
    shifted = date(year, day.month, min(day.day, 28) if day.month == 2 else day.day)
    delta = (day.weekday() - shifted.weekday()) % 7
    return shifted + timedelta(days=delta if delta <= 3 else delta - 7)


def _occ(mapping, year, first, last, estimated, name=None):
    return {'mapping_code': mapping, 'code': f'{mapping}_{year}', 'name': name or '', 'year': year,
            'effective_from': first, 'effective_to': last, 'estimated': estimated}


def special_day_occurrences() -> list[dict]:
    out = []
    for y in YEARS:
        out += [
            _occ('NEW_YEAR', y, D(y, 1, 1), D(y, 1, 1), False),
            _occ('COMMEMORATION', y, D(y, 12, 1), D(y, 12, 1), False),
            _occ('NATIONAL_DAY', y, D(y, 12, 2), D(y, 12, 3), False),
            _occ('CHRISTMAS', y, D(y, 12, 25), D(y, 12, 25), False),
            _occ('EASTER', y, _EASTER[y] - timedelta(days=2), _EASTER[y] + timedelta(days=1), False),
            _occ('FESTIVE', y, D(y, 12, 24), D(y + 1, 1, 2), False),
            _occ('SUMMER_LOW', y, D(y, 6, 15), D(y, 9, 15), False),
            _occ('SCHOOL_WINTER', y, D(y, 12, 15), D(y + 1, 1, 4), True),
            _occ('SCHOOL_SUMMER', y, D(y, 7, 1), D(y, 8, 25), True),
            _occ('SCHOOL_SPRING', y, _EASTER[y] - timedelta(days=9), _EASTER[y] + timedelta(days=7), True),
        ]
        ramadan, fitr, adha, hijri, prophet = _ISLAMIC[y]
        out += [
            _occ('RAMADAN', y, ramadan, fitr - timedelta(days=1), True),
            _occ('EID_FITR', y, fitr, fitr + timedelta(days=2), True),
            _occ('ARAFAT', y, adha - timedelta(days=1), adha - timedelta(days=1), True),
            _occ('EID_ADHA', y, adha, adha + timedelta(days=2), True),
            _occ('HIJRI_NEW_YEAR', y, hijri, hijri, True),
            _occ('PROPHET_BIRTHDAY', y, prophet, prophet, True),
        ]
    return out


def special_event_occurrences() -> list[dict]:
    out = []
    for code, known in _EVENTS.items():
        for y in YEARS:
            if code == 'AIRSHOW' and y % 2 == 0:
                continue
            if y in known:
                first, last = known[y]
                out.append(_occ(code, y, first, last, (code, y) not in _KNOWN))
            else:
                ref = max(k for k in known if k < y) if any(k < y for k in known) else min(known)
                first, last = known[ref]
                start = _same_week(first, first.year + (y - ref))
                out.append(_occ(code, y, start, start + (last - first), True))
    return out


OCCURRENCES = {'special-days': special_day_occurrences, 'special-events': special_event_occurrences}
