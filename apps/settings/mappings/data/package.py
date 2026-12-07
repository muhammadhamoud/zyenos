"""
Built-in package codes (group -> category -> standard code).

USALI: when a package is sold for one price, the revenue of each component is moved out of
Rooms revenue to the department that provides it (Food & Beverage, Other Operated Departments,
Miscellaneous Income) at its fair value. The descriptions say where each component goes.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'MEAL': ('Meal Packages', 'Single meals included in the room rate. USALI: allocated from Rooms to Food & Beverage revenue.'),
    'BRD': ('Board Packages', 'Meal plans covering two or more meals a day. USALI: the food and beverage portion is allocated to Food & Beverage revenue.'),
    'ACC': ('Access and Benefits', 'Access to facilities or lounges included in the rate. USALI: allocated to the department that provides the benefit.'),
    'UPS': ('Room Upselling Packages', 'Paid improvements to the room booked. USALI: stays in Rooms revenue.'),
    'STAY': ('Stay Extras', 'Extra time in the room beyond the booked stay. USALI: Rooms revenue.'),
    'EVT': ('Event Packages', 'Event or celebration items sold with the room. USALI: allocated to Food & Beverage or Other Operated Departments.'),
    'ADM': ('Administrative and Internal', 'Fees and internal items attached to the reservation. USALI: Miscellaneous Income or a balance-sheet item, not Rooms revenue.'),
}

CATEGORIES = {
    'BB': ('Breakfast', 'MEAL', 'Bed and breakfast plans.'),
    'LCH': ('Lunch', 'MEAL', 'Lunch included in the rate.'),
    'DIN': ('Dinner', 'MEAL', 'Dinner included in the rate.'),
    'HB': ('Half Board', 'BRD', 'Breakfast plus one main meal a day.'),
    'FB': ('Full Board', 'BRD', 'Breakfast, lunch and dinner every day.'),
    'CLB': ('Club Access', 'ACC', 'Club or executive lounge access.'),
    'UPG': ('Room Upgrade', 'UPS', 'Upgrade to a higher room type.'),
    'EXT': ('Stay Extension', 'STAY', 'Early check-in, late check-out and day extensions.'),
    'GALA': ('Gala Dinner', 'EVT', 'Compulsory or optional gala dinners.'),
    'SEV': ('Seasonal Event', 'EVT', 'Packages for a season or holiday event.'),
    'ADC': ('Administrative Charge', 'ADM', 'Administrative and handling charges.'),
}

CODES = [
    ('BB', 'Breakfast', 'BB', 'Breakfast included in the room rate (bed and breakfast). USALI: the breakfast value is allocated from Rooms to Food & Beverage revenue.'),
    ('LCH', 'Lunch', 'LCH', 'Lunch included in the room rate. USALI: allocated to Food & Beverage revenue.'),
    ('DIN', 'Dinner', 'DIN', 'Dinner included in the room rate. USALI: allocated to Food & Beverage revenue.'),
    ('HB', 'Half Board', 'HB', 'Breakfast and one main meal (lunch or dinner) a day. USALI: the meal value is allocated to Food & Beverage revenue.'),
    ('FB', 'Full Board', 'FB', 'Breakfast, lunch and dinner a day. USALI: the meal value is allocated to Food & Beverage revenue.'),
    ('CLB', 'Club Access', 'CLB', 'Club or executive lounge access, usually with breakfast, refreshments and evening drinks. USALI: the food and beverage part goes to Food & Beverage revenue, the rest stays in Rooms.'),
    ('UPG', 'Room Upgrade', 'UPG', 'Paid upgrade to a higher room category. USALI: Rooms revenue.'),
    ('EXT', 'Stay Extension', 'EXT', 'Early check-in, late check-out or extra hours in the room. USALI: Rooms revenue (other rooms revenue when it is not a full night).'),
    ('GALA', 'Gala Dinner', 'GALA', 'Gala dinner sold with the stay, often compulsory on festive nights. USALI: Food & Beverage revenue.'),
    ('SEV', 'Seasonal Event', 'SEV', 'Package for a seasonal or holiday event (tickets, activities). USALI: allocated to Other Operated Departments or Miscellaneous Income.'),
    ('ADC', 'Administrative Charge', 'ADC', 'Administrative, booking or handling fee attached to the reservation. USALI: Miscellaneous Income, not Rooms revenue.'),
]

DEFAULT_PACKAGE_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Packages')


def get_default_package_structure():
    return list(DEFAULT_PACKAGE_STRUCTURE)
