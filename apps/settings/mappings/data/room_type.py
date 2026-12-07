"""
Built-in room types (group -> category -> standard room type).

USALI: every guest room counts in rooms available, whatever its type. Suites, villas and
apartments count as one room each unless they are sold as separate keys.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'GRS': ('Guest Rooms', 'Entry-level guest rooms that make up most of the inventory.'),
    'PRM': ('Premium Rooms', 'Rooms above entry level for size, view or furnishings.'),
    'EXE': ('Club Executive Rooms', 'Rooms that come with club lounge access and benefits.'),
    'STE': ('Suites', 'Rooms with a separate living area.'),
    'VIL': ('Villa', 'Stand-alone villas.'),
    'APT': ('Apartments', 'Serviced apartments with kitchen facilities.'),
}

CATEGORIES = {
    'STD': ('Standard', 'GRS', 'Standard rooms.'),
    'DLX': ('Deluxe', 'GRS', 'Deluxe rooms.'),
    'SUP': ('Superior', 'PRM', 'Superior rooms.'),
    'PRM': ('Premium', 'PRM', 'Premium rooms.'),
    'CLB': ('Club Room', 'EXE', 'Club rooms with lounge access.'),
    'EXE': ('Executive Room', 'EXE', 'Executive rooms with lounge access.'),
    'SSU': ('Smaller Suites', 'STE', 'Junior and one-bedroom suites.'),
    'CSU': ('Club Suites', 'STE', 'Suites with club lounge access.'),
    'VIL': ('Villa', 'VIL', 'Villas.'),
    'APT': ('Apartment', 'APT', 'Apartments.'),
}

CODES = [
    ('STD', 'Standard Room', 'STD', 'Base room type with the standard size and amenities.'),
    ('DLX', 'Deluxe Room', 'DLX', 'Larger or better-furnished room than standard.'),
    ('SUP', 'Superior Room', 'SUP', 'Room with a better view, floor or furnishing than deluxe.'),
    ('PRM', 'Premium Room', 'PRM', 'Top non-club room category.'),
    ('CLB', 'Club Room', 'CLB', 'Room with club lounge access (breakfast, refreshments, evening drinks).'),
    ('EXE', 'Executive Room', 'EXE', 'Executive-floor room with lounge access and business amenities.'),
    ('JSU', 'Junior Suite', 'SSU', 'Large room with a sitting area that is not fully separate.'),
    ('STE', 'Suite', 'SSU', 'Suite with a bedroom and a separate living room.'),
    ('CSU', 'Club Suite', 'CSU', 'Suite with club lounge access.'),
    ('VIL', 'Villa', 'VIL', 'Stand-alone villa, often with a private pool or garden.'),
]

APARTMENT_CODES = [
    ('APT', 'Apartment', 'APT', 'Serviced apartment with a kitchen, for longer stays.'),
]

DEFAULT_ROOM_TYPE_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Room types')
APARTMENT_ROOM_TYPE_STRUCTURE = hierarchy(GROUPS, CATEGORIES, APARTMENT_CODES, label='Apartment room types')


def get_default_room_type_structure(include_apartments=False):
    structure = list(DEFAULT_ROOM_TYPE_STRUCTURE)
    if include_apartments:
        structure.extend(APARTMENT_ROOM_TYPE_STRUCTURE)
    return structure
