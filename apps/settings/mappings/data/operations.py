"""
Built-in defaults for the two-level domains (category -> standard code): events, revenue types
and transaction codes. Used when a property has no other property to copy its hierarchy from
(see services/standardize.py) and by `seed_default_domain_for_property`.

Each row is one standard code with its category.
"""


def _rows(structure):
    return [
        {'group_code': group_code, 'group_name': group_name, 'mapping_code': code, 'mapping_name': name}
        for (group_code, group_name), codes in structure
        for code, name in codes
    ]


EVENT_STRUCTURE = [
    (('MEAL', 'Meals'), [
        ('BREAKFAST', 'Breakfast'), ('LUNCH', 'Lunch'), ('DINNER', 'Dinner'),
        ('COFFEE_BREAK', 'Coffee break'), ('RECEPTION', 'Reception / cocktail'),
    ]),
    (('MEETING', 'Meetings'), [
        ('MEETING', 'Meeting'), ('CONFERENCE', 'Conference'), ('BREAKOUT', 'Breakout / training'),
    ]),
    (('SOCIAL', 'Social'), [
        ('WEDDING', 'Wedding'), ('PARTY', 'Party / gala'),
    ]),
    (('OTHER', 'Other'), [
        ('HOLD', 'Space hold'), ('SETUP', 'Setup / teardown'), ('OTHER', 'Other'),
    ]),
]

REVENUE_TYPE_STRUCTURE = [
    (('FNB', 'Food & beverage'), [
        ('FOOD', 'Food'), ('BEVERAGE', 'Beverage'),
    ]),
    (('RENTAL', 'Rental'), [
        ('ROOM_RENTAL', 'Function space rental'),
    ]),
    (('AV', 'Audio visual'), [
        ('AUDIO_VISUAL', 'Audio visual'),
    ]),
    (('OTHER', 'Other'), [
        ('LEISURE', 'Leisure & recreation'), ('MISC', 'Miscellaneous'),
    ]),
]

TRANSACTION_CODE_STRUCTURE = [
    (('ROOMS', 'Rooms revenue'), [
        ('ROOM', 'Room revenue'), ('ROOM_ADJ', 'Room adjustment'), ('NO_SHOW', 'No-show / cancellation'),
    ]),
    (('FNB', 'Food & beverage revenue'), [
        ('FOOD', 'Food'), ('BEVERAGE', 'Beverage'), ('MINIBAR', 'Minibar'), ('BANQUET', 'Banquet / catering'),
    ]),
    (('OTHER_REV', 'Other revenue'), [
        ('SPA', 'Spa & wellness'), ('LAUNDRY', 'Laundry'), ('TRANSPORT', 'Transport'),
        ('TELECOM', 'Telecom'), ('PARKING', 'Parking'), ('MISC_REV', 'Miscellaneous revenue'),
    ]),
    (('TAX', 'Taxes & fees'), [
        ('VAT', 'VAT'), ('SERVICE_CHARGE', 'Service charge'), ('MUNICIPALITY_FEE', 'Municipality fee'),
        ('TOURISM_FEE', 'Tourism fee'),
    ]),
    (('PAYMENT', 'Payments'), [
        ('CASH', 'Cash'), ('CARD', 'Credit card'), ('CITY_LEDGER', 'City ledger'), ('DEPOSIT', 'Deposit'),
    ]),
    (('NON_REV', 'Non-revenue'), [
        ('PAID_OUT', 'Paid out'), ('TRANSFER', 'Transfer'), ('NON_REV_OTHER', 'Other non-revenue'),
    ]),
]


def get_default_event_structure():
    return _rows(EVENT_STRUCTURE)


def get_default_revenue_type_structure():
    return _rows(REVENUE_TYPE_STRUCTURE)


def get_default_transaction_code_structure():
    return _rows(TRANSACTION_CODE_STRUCTURE)
