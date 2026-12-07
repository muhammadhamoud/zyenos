"""
Built-in day-of-week codes (weekday / weekend -> day).

USALI statistics (occupancy, ADR, RevPAR) are often split into weekday and weekend nights. The
default weekend is Saturday and Sunday (UAE since 2022); change the group of a day on the
Mappings page where the local weekend differs.
"""

from apps.settings.mappings.data import check_codes

GROUPS = {
    'WD': ('Weekday', 'Weekday nights, usually driven by business demand.'),
    'WE': ('Weekend', 'Weekend nights, usually driven by leisure demand.'),
}

DAYS = [
    ('MON', 'Monday', 'WD'), ('TUE', 'Tuesday', 'WD'), ('WED', 'Wednesday', 'WD'), ('THU', 'Thursday', 'WD'),
    ('FRI', 'Friday', 'WD'), ('SAT', 'Saturday', 'WE'), ('SUN', 'Sunday', 'WE'),
]

check_codes('Day of week groups', GROUPS)
check_codes('Day of week codes', [d[0] for d in DAYS])

DEFAULT_DAY_OF_WEEK_STRUCTURE = [
    {'day_code': code, 'day_name': name, 'group_code': group, 'group_name': GROUPS[group][0],
     'group_description': GROUPS[group][1], 'description': f'Nights starting on {name}.'}
    for code, name, group in DAYS
]
