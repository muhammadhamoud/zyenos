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


from apps.settings.mappings.data import check_codes


def _rows(structure, label):
    check_codes(f'{label} categories', [g[0] for g, _ in structure])
    check_codes(f'{label} codes', [c[0] for _, codes in structure for c in codes])
    return [
        {'group_code': group_code, 'group_name': group_name, 'group_description': group_description,
         'mapping_code': code, 'mapping_name': name, 'description': description}
        for (group_code, group_name, group_description), codes in structure
        for code, name, description in codes
    ]


# The forecast reads these calendars: public and religious holidays win over seasons and school
# breaks, and the DIS category (CLS above all) is left out of learning.
SPECIAL_DAY_STRUCTURE = [
    (('PUB', 'Public holidays', 'Official public holidays: businesses close and leisure travel rises.'), [
        ('NYD', "New Year's Day", 'New Year public holiday, 1 January.'),
        ('COM', 'Commemoration Day', 'UAE Commemoration (Martyrs) Day, 1 December.'),
        ('NAT', 'National Day', 'UAE National Day holiday, 2 to 3 December.'),
    ]),
    (('REL', 'Religious', 'Religious holidays and periods. Islamic dates follow the moon sighting and are estimates.'), [
        ('RAM', 'Ramadan', 'The holy month: lower corporate and leisure demand, later meal times.'),
        ('EIDF', 'Eid al-Fitr', 'Holiday at the end of Ramadan: strong regional leisure demand.'),
        ('ARF', 'Arafat Day', 'The day before Eid al-Adha, a public holiday.'),
        ('EIDA', 'Eid al-Adha', 'Feast of the Sacrifice: strong regional leisure demand.'),
        ('HNY', 'Islamic New Year', 'First day of Muharram, a public holiday.'),
        ('PBD', "Prophet's Birthday", 'Mawlid, a public holiday.'),
        ('XMS', 'Christmas', 'Christmas Day, 25 December: strong European leisure demand.'),
        ('EST', 'Easter', 'Easter weekend, Good Friday to Easter Monday: European travel peak.'),
    ]),
    (('SCH', 'School holidays', 'School breaks that drive family travel. Dates are estimates: check the local calendar.'), [
        ('SWIN', 'Winter school break', 'Winter school holidays, mid-December to early January.'),
        ('SSPR', 'Spring school break', 'Spring school holidays around Easter.'),
        ('SSUM', 'Summer school break', 'Summer school holidays, July to August.'),
    ]),
    (('SEA', 'Seasons', 'Demand seasons of the destination.'), [
        ('FES', 'Festive season (Christmas to New Year)', 'Peak season from Christmas Eve to 2 January.'),
        ('SLOW', 'Summer low season', 'Hot-weather low season, mid-June to mid-September.'),
    ]),
    # Not learned from: the forecast leaves these dates out of training, last year and the pickup windows.
    # A future CLS gets no pickup (the forecast stays at what is on the books).
    (('DIS', 'Disruptions (left out of learning)', 'Dates the forecast ignores when learning, because demand was not normal.'), [
        ('CLS', 'Closure / renovation', 'The hotel or part of it was closed. No pickup is forecast for future closure dates.'),
        ('MKD', 'Market disruption', 'Demand was disrupted by an outside event, such as a pandemic, flooding or a crisis.'),
    ]),
]

SPECIAL_EVENT_STRUCTURE = [
    (('EXH', 'Exhibitions & conferences', 'Trade shows and conferences that fill the city with business travellers.'), [
        ('GTX', 'GITEX Global', 'Technology exhibition, Dubai World Trade Centre, October.'),
        ('GLF', 'Gulfood', 'Food and beverage trade show, Dubai, January / February.'),
        ('ARH', 'Arab Health / World Health Expo', 'Healthcare exhibition, Dubai, January / February.'),
        ('ATM', 'Arabian Travel Market', 'Travel trade show, Dubai, April / May.'),
        ('BIG5', 'Big 5 Global', 'Construction exhibition, Dubai, November.'),
        ('DAS', 'Dubai Airshow', 'Aerospace show, Dubai World Central, November of odd years.'),
    ]),
    (('SPT', 'Sports', 'Sporting events that bring visitors to the destination.'), [
        ('DWC', 'Dubai World Cup (racing)', 'Horse racing, Meydan, late March / early April.'),
        ('ADGP', 'Abu Dhabi Grand Prix', 'Formula 1 race, Yas Marina, late November / December.'),
        ('D7S', 'Dubai Sevens (rugby)', 'Rugby sevens tournament, Dubai, late November / early December.'),
    ]),
    (('CITY', 'City events', 'Festivals organised by the city.'), [
        ('DSF', 'Dubai Shopping Festival', 'City-wide shopping festival, December to January.'),
    ]),
    (('OTH', 'Other', 'Other events that affect demand.'), [
        ('CNC', 'Concert / entertainment', 'Concerts and entertainment events.'),
        ('OTH', 'Other event', 'Any other event.'),
    ]),
]

# Codes of earlier releases -> today's codes. Properties set up before the short codes keep their
# old codes; the forecast and the calendar page read both, and nothing is added twice.
LEGACY_CODES = {
    'PUBLIC': 'PUB', 'RELIGIOUS': 'REL', 'SCHOOL': 'SCH', 'SEASON': 'SEA', 'DISRUPTION': 'DIS',
    'EXHIBITION': 'EXH', 'SPORTS': 'SPT', 'OTHER': 'OTH',
    'NEW_YEAR': 'NYD', 'COMMEMORATION': 'COM', 'NATIONAL_DAY': 'NAT', 'RAMADAN': 'RAM', 'EID_FITR': 'EIDF',
    'ARAFAT': 'ARF', 'EID_ADHA': 'EIDA', 'HIJRI_NEW_YEAR': 'HNY', 'PROPHET_BIRTHDAY': 'PBD', 'CHRISTMAS': 'XMS',
    'EASTER': 'EST', 'SCHOOL_WINTER': 'SWIN', 'SCHOOL_SPRING': 'SSPR', 'SCHOOL_SUMMER': 'SSUM', 'FESTIVE': 'FES',
    'SUMMER_LOW': 'SLOW', 'CLOSURE': 'CLS',
    'GTX': 'GTX', 'GLF': 'GLF', 'ARH': 'ARH', 'DAS': 'DAS', 'DWC': 'DWC',
    'ADGP': 'ADGP', 'D7S': 'D7S', 'CONCERT': 'CNC',
}
# Market disruption was DISRUPTION (the same code as its category); categories and codes are
# looked up separately, so the code is mapped here and the category above.
LEGACY_DAY_CODES = {**LEGACY_CODES, 'DISRUPTION': 'MKD'}


def canonical(code: str | None, *, category: bool = False) -> str:
    """Today's code for a calendar category (category=True) or standard day / event code."""
    code = (code or '').upper()
    return (LEGACY_CODES if category else LEGACY_DAY_CODES).get(code, code)


def get_default_special_day_structure():
    return _rows(SPECIAL_DAY_STRUCTURE, 'Special days')


def get_default_special_event_structure():
    return _rows(SPECIAL_EVENT_STRUCTURE, 'Special events')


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
    'GTX': {2024: (D(2024, 10, 14), D(2024, 10, 18)), 2025: (D(2025, 10, 13), D(2025, 10, 17))},
    'GLF': {2024: (D(2024, 2, 19), D(2024, 2, 23)), 2025: (D(2025, 2, 17), D(2025, 2, 21)), 2026: (D(2026, 1, 26), D(2026, 1, 30))},
    'ARH': {2024: (D(2024, 1, 29), D(2024, 2, 1)), 2025: (D(2025, 1, 27), D(2025, 1, 30)), 2026: (D(2026, 2, 9), D(2026, 2, 12))},
    'ATM': {2024: (D(2024, 5, 6), D(2024, 5, 9)), 2025: (D(2025, 4, 28), D(2025, 5, 1))},
    'BIG5': {2024: (D(2024, 11, 26), D(2024, 11, 29)), 2025: (D(2025, 11, 24), D(2025, 11, 27))},
    'DAS': {2025: (D(2025, 11, 17), D(2025, 11, 21)), 2027: (D(2027, 11, 15), D(2027, 11, 19))},   # odd years
    'DWC': {2024: (D(2024, 3, 30), D(2024, 3, 30)), 2025: (D(2025, 4, 5), D(2025, 4, 5))},
    'ADGP': {2024: (D(2024, 12, 6), D(2024, 12, 8)), 2025: (D(2025, 12, 5), D(2025, 12, 7))},
    'D7S': {2024: (D(2024, 11, 30), D(2024, 12, 1)), 2025: (D(2025, 11, 29), D(2025, 11, 30))},
    'DSF': {2024: (D(2023, 12, 8), D(2024, 1, 14)), 2025: (D(2024, 12, 6), D(2025, 1, 12)), 2026: (D(2025, 12, 5), D(2026, 1, 11))},
}
_KNOWN = {  # dates published by the organizers at the time of writing; the others are estimates
    ('GTX', 2024), ('GTX', 2025), ('GLF', 2024), ('GLF', 2025), ('ARH', 2024), ('ARH', 2025),
    ('ATM', 2024), ('ATM', 2025), ('BIG5', 2024), ('DAS', 2025), ('DWC', 2024), ('DWC', 2025),
    ('ADGP', 2024), ('ADGP', 2025), ('D7S', 2024), ('DSF', 2024), ('DSF', 2025),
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
            _occ('NYD', y, D(y, 1, 1), D(y, 1, 1), False),
            _occ('COM', y, D(y, 12, 1), D(y, 12, 1), False),
            _occ('NAT', y, D(y, 12, 2), D(y, 12, 3), False),
            _occ('XMS', y, D(y, 12, 25), D(y, 12, 25), False),
            _occ('EST', y, _EASTER[y] - timedelta(days=2), _EASTER[y] + timedelta(days=1), False),
            _occ('FES', y, D(y, 12, 24), D(y + 1, 1, 2), False),
            _occ('SLOW', y, D(y, 6, 15), D(y, 9, 15), False),
            _occ('SWIN', y, D(y, 12, 15), D(y + 1, 1, 4), True),
            _occ('SSUM', y, D(y, 7, 1), D(y, 8, 25), True),
            _occ('SSPR', y, _EASTER[y] - timedelta(days=9), _EASTER[y] + timedelta(days=7), True),
        ]
        ramadan, fitr, adha, hijri, prophet = _ISLAMIC[y]
        out += [
            _occ('RAM', y, ramadan, fitr - timedelta(days=1), True),
            _occ('EIDF', y, fitr, fitr + timedelta(days=2), True),
            _occ('ARF', y, adha - timedelta(days=1), adha - timedelta(days=1), True),
            _occ('EIDA', y, adha, adha + timedelta(days=2), True),
            _occ('HNY', y, hijri, hijri, True),
            _occ('PBD', y, prophet, prophet, True),
        ]
    return out


def special_event_occurrences() -> list[dict]:
    out = []
    for code, known in _EVENTS.items():
        for y in YEARS:
            if code == 'DAS' and y % 2 == 0:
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
