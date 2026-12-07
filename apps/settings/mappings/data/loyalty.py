"""
Built-in loyalty codes: programme (group) -> tier level (category) -> status (standard code).

One group per hotel loyalty programme, plus a generic programme for independent hotels. Every
programme's statuses fall into the same three tier levels, so they can be compared across brands:

    Base       members with no elite benefits
    Elite      mid elite statuses (bonus points, late check-out, upgrades where available)
    Top elite  the highest statuses (suite upgrades, lounge access, guaranteed availability)

Status codes are the 2-letter programme prefix plus 2 letters for the status (MRGD = Marriott
Gold Elite). Statuses are those of the programmes at the time of writing; programmes change their
tiers, so check them against the property's Opera membership levels.

USALI: loyalty programme costs are an undistributed Sales & Marketing expense; rooms paid with
points are reported in the Transient Qualified segment.
"""

from apps.settings.mappings.data import hierarchy

TIER_LEVELS = {
    'B': ('Base', 'Members with no elite status.'),
    'E': ('Elite', 'Mid elite statuses.'),
    'T': ('Top elite', 'The highest elite statuses.'),
}

# group code: (programme name, description, category prefix, [(code, status, tier level, description)])
PROGRAMMES = {
    'LOY': ('Loyalty Membership', 'Generic programme, for independent hotels or a programme not listed.', 'LY', [
        ('BASE', 'Base Member', 'B', 'Entry-level member who earns points but has no elite benefits.'),
        ('SLV', 'Silver Member', 'E', 'First elite level, such as late check-out and bonus points.'),
        ('GOLD', 'Gold Member', 'E', 'Mid elite level, such as room upgrades and lounge access where offered.'),
        ('PLAT', 'Platinum Member', 'T', 'Top level, with suite upgrades, lounge access and guaranteed availability.'),
    ]),
    'MAR': ('Marriott Bonvoy', 'Marriott International loyalty programme.', 'MR', [
        ('MRMB', 'Marriott Member', 'B', 'Marriott Bonvoy member without elite status.'),
        ('MRSL', 'Marriott Silver Elite', 'E', 'Marriott Silver Elite (10 nights a year): bonus points, priority late check-out.'),
        ('MRGD', 'Marriott Gold Elite', 'E', 'Marriott Gold Elite (25 nights): enhanced room upgrade, 2 pm late check-out.'),
        ('MRPL', 'Marriott Platinum Elite', 'T', 'Marriott Platinum Elite (50 nights): suite upgrades, lounge access, welcome gift, 4 pm check-out.'),
        ('MRTI', 'Marriott Titanium Elite', 'T', 'Marriott Titanium Elite (75 nights): Platinum benefits plus 48-hour guaranteed availability.'),
        ('MRAM', 'Marriott Ambassador Elite', 'T', 'Marriott Ambassador Elite (100 nights and qualifying spend): personal ambassador, Your24 check-in.'),
    ]),
    'IHG': ('IHG One Rewards', 'IHG Hotels & Resorts loyalty programme.', 'IH', [
        ('IHCL', 'IHG Club Member', 'B', 'IHG One Rewards Club member without elite status.'),
        ('IHSL', 'IHG Silver Elite', 'E', 'IHG Silver Elite (10 nights a year): bonus points, late check-out.'),
        ('IHGD', 'IHG Gold Elite', 'E', 'IHG Gold Elite (20 nights): more bonus points, welcome amenity.'),
        ('IHPL', 'IHG Platinum Elite', 'T', 'IHG Platinum Elite (40 nights): room upgrades, guaranteed availability, early check-in.'),
        ('IHDM', 'IHG Diamond Elite', 'T', 'IHG Diamond Elite (70 nights): highest upgrades, Diamond welcome amenity, dedicated support.'),
    ]),
    'HLT': ('Hilton Honors', 'Hilton loyalty programme.', 'HH', [
        ('HHMB', 'Hilton Member', 'B', 'Hilton Honors member without elite status.'),
        ('HHSL', 'Hilton Silver', 'E', 'Hilton Silver (10 nights a year): bonus points, fifth reward night free.'),
        ('HHGD', 'Hilton Gold', 'E', 'Hilton Gold (40 nights): room upgrades, daily food and beverage credit or breakfast.'),
        ('HHDM', 'Hilton Diamond', 'T', 'Hilton Diamond (60 nights): upgrades up to one-bedroom suites, executive lounge access, 48-hour guarantee.'),
    ]),
    'ACC': ('Accor ALL', 'Accor loyalty programme (ALL - Accor Live Limitless).', 'AC', [
        ('ACCL', 'Accor Classic', 'B', 'ALL Classic member without elite status.'),
        ('ACSL', 'Accor Silver', 'E', 'ALL Silver: bonus points, late check-out subject to availability.'),
        ('ACGD', 'Accor Gold', 'E', 'ALL Gold: room upgrade, welcome drink, early check-in.'),
        ('ACPL', 'Accor Platinum', 'T', 'ALL Platinum: suite upgrades, lounge access, guaranteed availability.'),
        ('ACDM', 'Accor Diamond', 'T', 'ALL Diamond: Platinum benefits plus dining and partner privileges.'),
    ]),
    'HYT': ('World of Hyatt', 'Hyatt loyalty programme.', 'HY', [
        ('HYMB', 'Hyatt Member', 'B', 'World of Hyatt member without elite status.'),
        ('HYDS', 'Hyatt Discoverist', 'E', 'Hyatt Discoverist (10 nights a year): preferred room, late check-out.'),
        ('HYEX', 'Hyatt Explorist', 'E', 'Hyatt Explorist (30 nights): room upgrades, 2 pm check-out.'),
        ('HYGL', 'Hyatt Globalist', 'T', 'Hyatt Globalist (60 nights): suite upgrades, breakfast, lounge access, 4 pm check-out.'),
    ]),
    'WYN': ('Wyndham Rewards', 'Wyndham Hotels & Resorts loyalty programme.', 'WY', [
        ('WYBL', 'Wyndham Blue', 'B', 'Wyndham Rewards Blue member without elite status.'),
        ('WYGD', 'Wyndham Gold', 'E', 'Wyndham Gold (5 nights a year): late check-out, preferred room.'),
        ('WYPL', 'Wyndham Platinum', 'E', 'Wyndham Platinum (15 nights): early check-in, room upgrade.'),
        ('WYDM', 'Wyndham Diamond', 'T', 'Wyndham Diamond (40 nights): suite upgrade, welcome amenity, status match.'),
    ]),
    'CHC': ('Choice Privileges', 'Choice Hotels loyalty programme.', 'CH', [
        ('CHMB', 'Choice Member', 'B', 'Choice Privileges member without elite status.'),
        ('CHGD', 'Choice Gold', 'E', 'Choice Gold (10 nights a year): bonus points, late check-out.'),
        ('CHPL', 'Choice Platinum', 'E', 'Choice Platinum (20 nights): room upgrade, more bonus points.'),
        ('CHDM', 'Choice Diamond', 'T', 'Choice Diamond (40 nights): best upgrades and bonus points.'),
    ]),
    'RAD': ('Radisson Rewards', 'Radisson Hotel Group loyalty programme.', 'RD', [
        ('RDCL', 'Radisson Club', 'B', 'Radisson Rewards Club member without elite status.'),
        ('RDPR', 'Radisson Premium', 'E', 'Radisson Premium: bonus points, room upgrade, early check-in.'),
        ('RDVP', 'Radisson VIP', 'T', 'Radisson VIP: highest bonus points, upgrades and late check-out.'),
    ]),
    'BWR': ('Best Western Rewards', 'Best Western Hotels & Resorts loyalty programme.', 'BW', [
        ('BWBL', 'Best Western Blue', 'B', 'Best Western Rewards Blue member without elite status.'),
        ('BWGD', 'Best Western Gold', 'E', 'Best Western Gold: bonus points.'),
        ('BWPL', 'Best Western Platinum', 'E', 'Best Western Platinum: more bonus points, room upgrade.'),
        ('BWDM', 'Best Western Diamond', 'T', 'Best Western Diamond: top bonus points, best room upgrade.'),
        ('BWDS', 'Best Western Diamond Select', 'T', 'Best Western Diamond Select: the highest status.'),
    ]),
    'GHA': ('GHA DISCOVERY', 'Global Hotel Alliance programme (Kempinski, Anantara, Pan Pacific, NH and other brands).', 'GH', [
        ('GHSL', 'GHA Silver', 'B', 'GHA DISCOVERY Silver: entry level, member rates and DISCOVERY Dollars.'),
        ('GHGD', 'GHA Gold', 'E', 'GHA DISCOVERY Gold: room upgrade, early check-in or late check-out.'),
        ('GHPL', 'GHA Platinum', 'T', 'GHA DISCOVERY Platinum: two-category upgrade, guaranteed availability.'),
        ('GHTI', 'GHA Titanium', 'T', 'GHA DISCOVERY Titanium: suite upgrades and the highest privileges.'),
    ]),
}

GROUPS = {code: (name, description) for code, (name, description, _prefix, _statuses) in PROGRAMMES.items()}

# One category per programme and tier level, e.g. MRB = Marriott Base, MRT = Marriott Top elite.
CATEGORIES = {
    f'{prefix}{level}': (f'{name} - {TIER_LEVELS[level][0]}', group, f'{name}: {TIER_LEVELS[level][1].lower()}')
    for group, (name, _description, prefix, _statuses) in PROGRAMMES.items()
    for level in TIER_LEVELS
}

CODES = [
    (code, status, f'{PROGRAMMES[group][2]}{level}', description)
    for group, (_name, _description, _prefix, statuses) in PROGRAMMES.items()
    for code, status, level, description in statuses
]

DEFAULT_LOYALTY_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Loyalty')


def get_default_loyalty_structure():
    return list(DEFAULT_LOYALTY_STRUCTURE)
