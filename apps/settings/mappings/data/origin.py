"""
Built-in standard codes of the Booking Source list (shown as Booking Source; PMS origins of booking:
GDS, web, phone, ...), group -> category -> standard code.

USALI (11th edition) reports rooms revenue by channel: Direct (property, voice / CRO,
brand website, group sales) and Indirect (OTAs, GDS, wholesale). Channel costs such as
commissions and transaction fees are reported against the same channels.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'DIR': ('Direct', 'USALI Direct channels: bookings made with the hotel or brand without a third-party intermediary.'),
    'IND': ('Indirect', 'USALI Indirect channels: bookings through third parties that charge commission or fees (OTAs, GDS).'),
    'SYS': ('System Contribution', 'Bookings delivered by brand-system connections to wholesalers and travel websites.'),
}

CATEGORIES = {
    'BRC': ('Brand.com', 'DIR', 'USALI Direct - brand website and app.'),
    'DHT': ('Direct Hotel', 'DIR', 'USALI Direct - property: walk-in, phone, e-mail and PMS bookings.'),
    'VOI': ('Voice', 'DIR', 'USALI Direct - voice: central reservations office.'),
    'GRP': ('Group', 'DIR', 'USALI Direct - group bookings made through sales.'),
    'SAL': ('Sales', 'DIR', 'USALI Direct - bookings made by the sales team.'),
    'OTA': ('Online Travel Agencies', 'IND', 'USALI Indirect - online travel agencies.'),
    'GDS': ('Global Distribution Systems', 'IND', 'USALI Indirect - GDS bookings by travel agents.'),
    'WHL': ('Wholesale and Travel Web', 'SYS', 'Wholesale and travel-web connections (USALI Indirect - wholesale).'),
}

CODES = [
    ('WEB', 'Brand.com', 'BRC', 'Bookings on the brand or hotel website and app (USALI Direct).'),
    ('PROP', 'Property', 'DHT', 'Bookings entered by the hotel reservations team (USALI Direct - property).'),
    ('PMS', 'PMS', 'DHT', 'Bookings created directly in the PMS (USALI Direct - property).'),
    ('IHOS', 'IHOS', 'DHT', 'Bookings from the in-house operations system (USALI Direct - property).'),
    ('TEL', 'Telephone', 'DHT', 'Bookings phoned in to the hotel (USALI Direct - property).'),
    ('CCT', 'Call Center', 'DHT', 'Bookings from the hotel or cluster call center (USALI Direct - voice).'),
    ('EM', 'Email', 'DHT', 'Bookings e-mailed to the hotel (USALI Direct - property).'),
    ('WAK', 'Walkin', 'DHT', 'Guests arriving without a reservation (USALI Direct - property).'),
    ('CRO', 'CRO/VOICE', 'VOI', 'Bookings from the brand central reservations office (USALI Direct - voice).'),
    ('RL', 'Group', 'GRP', 'Group rooming lists and blocks (USALI Direct - group).'),
    ('WGRP', 'Web Group', 'GRP', 'Groups booked online through a group booking tool (USALI Direct - group).'),
    ('SALE', 'Sales', 'SAL', 'Bookings made by the sales team (USALI Direct).'),
    ('BDC', 'Booking.com', 'OTA', 'Bookings from Booking.com (USALI Indirect - OTA).'),
    ('EXP', 'Expedia.com', 'OTA', 'Bookings from Expedia Group sites (USALI Indirect - OTA).'),
    ('CTP', 'Ctrip.com', 'OTA', 'Bookings from Trip.com / Ctrip (USALI Indirect - OTA).'),
    ('OTT', 'Other OTAs', 'OTA', 'Bookings from other online travel agencies (USALI Indirect - OTA).'),
    ('AMA', 'Amadeus', 'GDS', 'Travel agent bookings through Amadeus (USALI Indirect - GDS).'),
    ('SAB', 'Sabre', 'GDS', 'Travel agent bookings through Sabre (USALI Indirect - GDS).'),
    ('GAL', 'Galileo', 'GDS', 'Travel agent bookings through Galileo / Travelport (USALI Indirect - GDS).'),
    ('WSP', 'Worldspan', 'GDS', 'Travel agent bookings through Worldspan / Travelport (USALI Indirect - GDS).'),
    ('WDY', 'Dynamic Wholesaler', 'WHL', 'Wholesalers booking at dynamic rates (USALI Indirect - wholesale).'),
    ('WTA', 'Web Travel Agent', 'WHL', 'Online agents connected through the brand system (USALI Indirect).'),
    ('TWN', 'Travel Web Net Rate', 'WHL', 'Net-rate bookings through TravelWeb (USALI Indirect - wholesale).'),
    ('TWB', 'TravelWeb', 'WHL', 'Bookings through TravelWeb (USALI Indirect).'),
    ('EML', 'Email', 'WHL', 'Wholesale bookings received by e-mail (USALI Indirect - wholesale).'),
]

DEFAULT_ORIGIN_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Booking sources')


def get_default_origin_structure():
    return list(DEFAULT_ORIGIN_STRUCTURE)
