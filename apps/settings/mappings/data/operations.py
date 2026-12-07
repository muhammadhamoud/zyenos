"""
Built-in defaults for the two-level domains (category -> standard code): events, revenue types
and transaction codes. Used when a property has no other property to copy its hierarchy from
(see services/standardize.py) and by `seed_default_domain_for_property`.

Transaction codes follow the USALI (11th edition) operated departments: Rooms, Food & Beverage,
Other Operated Departments and Miscellaneous Income. Taxes and service charges collected for
others are not revenue, and payments and transfers are settlements, not revenue.
"""

from apps.settings.mappings.data import flat

EVENT_GROUPS = {
    'MEAL': ('Meals', 'Catered meal functions. USALI: Food & Beverage revenue (banquets / catering).'),
    'MTG': ('Meetings', 'Meetings and conferences using function space. USALI: venue rental is Food & Beverage - other revenue.'),
    'SOC': ('Social', 'Social events such as weddings and parties (USALI SMERF and other group business).'),
    'OTH': ('Other', 'Space holds, set-up time and other bookings of function space.'),
}

EVENTS = [
    ('BKF', 'Breakfast', 'MEAL', 'Breakfast function for a group or event.'),
    ('LCH', 'Lunch', 'MEAL', 'Lunch function, seated or buffet.'),
    ('DIN', 'Dinner', 'MEAL', 'Dinner function, seated or buffet.'),
    ('COF', 'Coffee break', 'MEAL', 'Coffee break served during a meeting.'),
    ('RCP', 'Reception / cocktail', 'MEAL', 'Standing reception or cocktail with drinks and canapés.'),
    ('MTG', 'Meeting', 'MTG', 'Meeting or board meeting in a function room.'),
    ('CONF', 'Conference', 'MTG', 'Conference or convention, usually across several rooms and days.'),
    ('BRK', 'Breakout / training', 'MTG', 'Breakout session or training in a smaller room.'),
    ('WED', 'Wedding', 'SOC', 'Wedding ceremony or reception.'),
    ('PTY', 'Party / gala', 'SOC', 'Party, gala or celebration.'),
    ('HLD', 'Space hold', 'OTH', 'Function space held for a client without a scheduled event.'),
    ('SET', 'Setup / teardown', 'OTH', 'Time the room is blocked for setting up or clearing.'),
    ('OTH', 'Other', 'OTH', 'Any other function.'),
]

REVENUE_TYPE_GROUPS = {
    'FNB': ('Food & beverage', 'USALI Food & Beverage revenue from functions.'),
    'RNT': ('Rental', 'USALI Food & Beverage - other revenue: function space rental.'),
    'AV': ('Audio visual', 'USALI Food & Beverage - other revenue: audio-visual equipment and services.'),
    'OTH': ('Other', 'Other function revenue (USALI Other Operated Departments or Miscellaneous Income).'),
}

REVENUE_TYPES = [
    ('FOOD', 'Food', 'FNB', 'USALI Food revenue: food served at the function.'),
    ('BEV', 'Beverage', 'FNB', 'USALI Beverage revenue: drinks served at the function.'),
    ('FSR', 'Function space rental', 'RNT', 'USALI: rental of meeting and banquet rooms (Food & Beverage - other revenue).'),
    ('AV', 'Audio visual', 'AV', 'USALI: audio-visual equipment rental and technicians (Food & Beverage - other revenue).'),
    ('LSR', 'Leisure & recreation', 'OTH', 'Leisure activities sold with the event (USALI Other Operated Departments).'),
    ('MISC', 'Miscellaneous', 'OTH', 'Other function charges (USALI Miscellaneous Income).'),
]

TRANSACTION_GROUPS = {
    'RMS': ('Rooms revenue', 'USALI Rooms department revenue.'),
    'FNB': ('Food & beverage revenue', 'USALI Food & Beverage department revenue.'),
    'ORV': ('Other revenue', 'USALI Other Operated Departments and Miscellaneous Income.'),
    'TAX': ('Taxes & fees', 'Taxes and fees collected for the government or staff. USALI: not revenue, held as liabilities.'),
    'PAY': ('Payments', 'Settlements of guest and company accounts. Not revenue.'),
    'NREV': ('Non-revenue', 'Postings that move money or balances without earning revenue.'),
}

TRANSACTION_CODES = [
    ('RM', 'Room revenue', 'RMS', 'USALI Rooms revenue: room charges for nights sold.'),
    ('RADJ', 'Room adjustment', 'RMS', 'USALI: corrections and allowances on room revenue, reported against Rooms revenue.'),
    ('NSH', 'No-show / cancellation', 'RMS', 'USALI Other rooms revenue: no-show, late cancellation and attrition fees.'),
    ('FOOD', 'Food', 'FNB', 'USALI Food revenue from outlets, room service and banquets.'),
    ('BEV', 'Beverage', 'FNB', 'USALI Beverage revenue from outlets, room service and banquets.'),
    ('MBR', 'Minibar', 'FNB', 'USALI: minibar sales, reported in Food & Beverage revenue.'),
    ('BQT', 'Banquet / catering', 'FNB', 'USALI Food & Beverage revenue from banquets and catering.'),
    ('SPA', 'Spa & wellness', 'ORV', 'USALI Other Operated Departments: spa revenue.'),
    ('LDY', 'Laundry', 'ORV', 'USALI Other Operated Departments: guest laundry and dry cleaning.'),
    ('TRP', 'Transport', 'ORV', 'USALI Other Operated Departments: transportation and limousine.'),
    ('TEL', 'Telecom', 'ORV', 'USALI Miscellaneous Income or Other Operated Departments: telephone and internet charges.'),
    ('PRK', 'Parking', 'ORV', 'USALI Other Operated Departments: parking.'),
    ('MISC', 'Miscellaneous revenue', 'ORV', 'USALI Miscellaneous Income: commissions, cancellation fees not tied to rooms and other income.'),
    ('VAT', 'VAT', 'TAX', 'Value-added tax collected for the government. USALI: not revenue.'),
    ('SVC', 'Service charge', 'TAX', 'Mandatory service charge. USALI: revenue of the department when the hotel keeps it, a liability when it is paid to staff.'),
    ('MUN', 'Municipality fee', 'TAX', 'Municipality fee collected for the government. USALI: not revenue.'),
    ('TFE', 'Tourism fee', 'TAX', 'Tourism fee (such as Tourism Dirham) collected for the government. USALI: not revenue.'),
    ('CASH', 'Cash', 'PAY', 'Payment in cash.'),
    ('CARD', 'Credit card', 'PAY', 'Payment by credit or debit card.'),
    ('CL', 'City ledger', 'PAY', 'Balance transferred to a company or agent account for invoicing (accounts receivable).'),
    ('DEP', 'Deposit', 'PAY', 'Advance deposit received before arrival. USALI: a liability until the stay.'),
    ('PO', 'Paid out', 'NREV', 'Cash paid out on behalf of a guest and charged to their account.'),
    ('TRF', 'Transfer', 'NREV', 'Transfer of a balance between accounts.'),
    ('NRO', 'Other non-revenue', 'NREV', 'Other postings that are not revenue.'),
]


def get_default_event_structure():
    return flat(EVENT_GROUPS, EVENTS, label='Events')


def get_default_revenue_type_structure():
    return flat(REVENUE_TYPE_GROUPS, REVENUE_TYPES, label='Revenue types')


def get_default_transaction_code_structure():
    return flat(TRANSACTION_GROUPS, TRANSACTION_CODES, label='Transaction codes')
