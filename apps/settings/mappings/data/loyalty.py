"""
Built-in loyalty tier codes (group -> category -> standard code).

USALI: loyalty programme costs are an undistributed Sales & Marketing expense; rooms paid with
points are reported in the Transient Qualified segment.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'LOY': ('Loyalty Membership', 'Guests enrolled in a loyalty programme.'),
}

CATEGORIES = {
    'BASE': ('Base Tier', 'LOY', 'Entry-level members.'),
    'ELT': ('Elite Tier', 'LOY', 'Members with elite status.'),
    'PREM': ('Premium Tier', 'LOY', 'Members with the highest status.'),
}

CODES = [
    ('BASE', 'Base Member', 'BASE', 'Entry-level member who earns points but has no elite benefits.'),
    ('SLV', 'Silver Member', 'ELT', 'First elite level, such as late check-out and bonus points.'),
    ('GOLD', 'Gold Member', 'ELT', 'Mid elite level, such as room upgrades and lounge access where offered.'),
    ('PLAT', 'Platinum Member', 'PREM', 'Top level, with suite upgrades, lounge access and guaranteed availability.'),
]

DEFAULT_LOYALTY_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Loyalty')


def get_default_loyalty_structure():
    return list(DEFAULT_LOYALTY_STRUCTURE)
