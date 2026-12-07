"""
Built-in standard codes of the Origin list (shown as Origin; PMS channel codes): the sales office or team
that sourced the booking
(group -> category -> standard code).

USALI reports sales and marketing costs in the Sales & Marketing undistributed department.
These codes say which part of that organisation delivered the business, so revenue can be
compared with the cost of each team.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'SLS': ('Sales Channels', 'Business sourced by brand, regional and property sales teams (USALI Sales & Marketing).'),
    'GRP': ('Group Business', 'Group, convention and catering business sourced by group sales offices.'),
    'BD': ('Business Development', 'Business from lead-referral and business-development teams.'),
    'RES': ('Reservations and Support', 'Business taken by reservation and service centers.'),
    'NSO': ('National Sales Offices', 'Business sourced by the brand sales offices in each source country.'),
    'OTH': ('Other Channels', 'Leads and bookings from other sales programmes and tools.'),
}

CATEGORIES = {
    'GLB': ('Global Sales', 'SLS', 'Global sales organisation accounts.'),
    'REG': ('Regional Sales', 'SLS', 'Regional and market sales teams.'),
    'PRP': ('Property Sales', 'SLS', 'The hotel own sales team.'),
    'SPC': ('Specialized Sales', 'SLS', 'Segment, telesales and territory teams.'),
    'GRC': ('Group and Catering', 'GRP', 'Group and catering sales offices.'),
    'LDR': ('Lead Referral', 'BD', 'Regional lead-referral programmes.'),
    'BDV': ('Business Development', 'BD', 'Business-development and general sales agents.'),
    'SVC': ('Service Centers', 'RES', 'Sales and account service centers.'),
    'RSV': ('Reservations', 'RES', 'Worldwide reservations.'),
    'NSO': ('National Sales Offices', 'NSO', 'Country sales offices.'),
    'SCH': ('Special Channels', 'OTH', 'Other lead sources and sales tools.'),
}

CODES = [
    ('GSO', 'Global Sales Organization', 'GLB', 'Accounts managed by the global sales organisation.'),
    ('ISO', 'RC ISO', 'GLB', 'Accounts managed by the international sales organisation.'),
    ('MSL', 'Market Sales', 'REG', 'Accounts managed by a market (cluster) sales team.'),
    ('MSU', 'Market Sales/UK', 'REG', 'Accounts managed by the UK market sales team.'),
    ('PRS', 'Property Sales', 'PRP', 'Business sourced by the hotel own sales team.'),
    ('SEG', 'Segment Sales', 'SPC', 'Business sourced by a segment specialist team.'),
    ('TEL', 'Telesales', 'SPC', 'Business sourced by telesales.'),
    ('TER', 'Territory Sales', 'SPC', 'Business sourced by territory sales managers.'),
    ('ECN', 'EMEA Convention Network', 'GRC', 'Conventions sourced by the EMEA convention network.'),
    ('NCA', 'National Catering Accounts', 'GRC', 'Catering business from national catering accounts.'),
    ('NGA', 'National Group Accounts', 'GRC', 'Groups from national group accounts.'),
    ('NGS', 'National Group Sales', 'GRC', 'Groups sourced by national group sales.'),
    ('QGR', 'QuickGroup Response Team', 'GRC', 'Small groups handled by the quick group response team.'),
    ('EGD', 'EMEA Group Desk', 'GRC', 'Groups handled by the EMEA group desk.'),
    ('TCM', 'TCM Destination Sales', 'GRC', 'Business sourced by destination sales.'),
    ('LRM', 'MWLR (Midwest Lead Referral)', 'LDR', 'Leads from the Midwest lead-referral programme.'),
    ('LRN', 'NERLR (NE Region Lead Ref)', 'LDR', 'Leads from the North-East region lead-referral programme.'),
    ('LRW', 'WRLR (Western Region Lead Ref)', 'LDR', 'Leads from the Western region lead-referral programme.'),
    ('GEN', 'General Sales Agent', 'BDV', 'Business from a general sales agent representing the hotel.'),
    ('BDS', 'Business Development - SFO', 'BDV', 'Business from the business-development office.'),
    ('RBD', 'Renaissance Business Development', 'BDV', 'Business from the brand business-development team.'),
    ('SAL', 'Sales Center', 'SVC', 'Business booked by the sales center.'),
    ('WOR', 'Worldwide Reservations', 'RSV', 'Business booked by worldwide reservations.'),
    ('ACS', 'Account Sales', 'SVC', 'Business booked by the account sales center.'),
    ('NSC', 'NSO China', 'NSO', 'Business sourced by the China sales office.'),
    ('NSI', 'NSO India', 'NSO', 'Business sourced by the India sales office.'),
    ('NSP', 'NSO Philippines', 'NSO', 'Business sourced by the Philippines sales office.'),
    ('NST', 'NST Germany', 'NSO', 'Business sourced by the Germany sales office.'),
    ('NSL', 'NST Italy', 'NSO', 'Business sourced by the Italy sales office.'),
    ('NSO', 'NST Poland', 'NSO', 'Business sourced by the Poland sales office.'),
    ('NSS', 'NST South Africa', 'NSO', 'Business sourced by the South Africa sales office.'),
    ('NSK', 'NST Turkey', 'NSO', 'Business sourced by the Turkey sales office.'),
    ('NSU', 'NST UK', 'NSO', 'Business sourced by the UK sales office.'),
    ('EVE', 'EventCom Technology', 'SCH', 'Leads from the EventCom event platform.'),
    ('OSR', 'OSRN', 'SCH', 'Leads from the OSRN network.'),
    ('SCO', 'SCORE', 'SCH', 'Leads from the SCORE programme.'),
    ('SER', 'SERSO', 'SCH', 'Leads from SERSO.'),
    ('APC', 'APEC LPC', 'SCH', 'Leads from the APEC lead processing center.'),
    ('GCL', 'GC LPC', 'SCH', 'Leads from the GC lead processing center.'),
    ('MAR', 'MARCAM', 'SCH', 'Leads from MARCAM.'),
    ('MIL', 'MI LEADS', 'SCH', 'Leads from MI Leads.'),
]

DEFAULT_BOOKING_SOURCE_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Origins')


def get_default_booking_source_structure():
    return list(DEFAULT_BOOKING_SOURCE_STRUCTURE)
