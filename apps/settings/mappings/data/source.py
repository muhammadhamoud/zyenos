"""
Built-in source (travel agent / intermediary profile) codes (group -> category -> standard code).
The Travel agents domain uses the same hierarchy (data/travel_agency.py): edit it here.

USALI: commissions paid to these intermediaries are a Rooms department expense
(Commissions), and wholesale business is reported in the Transient Wholesale or Group
Tour / Wholesalers segments.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'LEI': ('Leisure Travel', 'Intermediaries selling leisure holidays and travel services.'),
    'WHL': ('Wholesale Distribution', 'Intermediaries buying rooms at net rates to resell (USALI Wholesale segments).'),
    'DIG': ('Digital Travel Channels', 'Online intermediaries (USALI Indirect - OTA).'),
    'BUS': ('Business Travel', 'Intermediaries managing corporate travel, meetings and events.'),
    'SPC': ('Specialized Travel Services', 'Niche travel agents and transport partners.'),
    'OTH': ('Other Sources', 'Internal and unclassified sources.'),
}

CATEGORIES = {
    'TOP': ('Tour Operators', 'LEI', 'Tour operators packaging rooms with travel.'),
    'RET': ('Retail Travel Agencies', 'LEI', 'High-street and online retail agents paid by commission.'),
    'DMC': ('Destination Services', 'LEI', 'Destination management and ground handling.'),
    'WHO': ('Wholesalers', 'WHL', 'Wholesalers on static or dynamic net rates.'),
    'B2B': ('Bed Banks & B2B Platforms', 'WHL', 'Bed banks, B2B platforms and consolidators.'),
    'OTA': ('Online Travel Agencies', 'DIG', 'Online travel agencies and metasearch.'),
    'CORP': ('Corporate Travel', 'BUS', 'Travel management companies and corporate agents.'),
    'MICE': ('Meetings & Events', 'BUS', 'Meeting, incentive, conference and event agencies.'),
    'SPEC': ('Specialized Travel', 'SPC', 'Luxury, religious and sports travel agents.'),
    'TRN': ('Transport Partners', 'SPC', 'Airlines and cruise lines.'),
    'INT': ('Internal', 'OTH', 'The hotel or company itself.'),
    'OTH': ('Other', 'OTH', 'Other and unknown sources.'),
}

CODES = [
    ('TO', 'Tour Operator', 'TOP', 'Company that packages rooms with flights and services and sells them as holidays.'),
    ('ITO', 'Inbound Tour Operator', 'TOP', 'Tour operator based in the destination serving foreign partners.'),
    ('PKO', 'Package Holiday Operator', 'TOP', 'Operator selling fixed package holidays.'),
    ('RTA', 'Retail Travel Agency', 'RET', 'Agent selling to travellers at public rates for a commission (USALI Rooms - Commissions).'),
    ('DMC', 'Destination Management Company', 'DMC', 'Local company organising groups, events and services in the destination.'),
    ('GRH', 'Ground Handler / Transfer Company', 'DMC', 'Company handling transfers and ground services.'),
    ('WTA', 'Wholesale Travel Agency', 'WHO', 'Agency buying rooms at net rates for resale (USALI Wholesale).'),
    ('WHS', 'Static Wholesaler (contracted rates)', 'WHO', 'Wholesaler on fixed seasonal contract rates (USALI Transient Wholesale).'),
    ('WHD', 'Dynamic Wholesaler (dynamic rates)', 'WHO', 'Wholesaler on rates linked to the public rate (USALI Transient Wholesale).'),
    ('BBK', 'Bed Bank', 'B2B', 'Online wholesaler selling rooms to agents and operators (USALI Wholesale).'),
    ('B2B', 'B2B Booking Platform', 'B2B', 'Trade-only booking platform for agents.'),
    ('CNS', 'Consolidator', 'B2B', 'Company pooling demand from many agents.'),
    ('OTA', 'Online Travel Agency', 'OTA', 'Online travel agency, merchant or agency model (USALI Indirect - OTA).'),
    ('META', 'Metasearch Travel Platform', 'OTA', 'Price comparison site sending bookings to the hotel or an agent.'),
    ('TMC', 'Travel Management Company', 'CORP', 'Agency managing business travel for companies (USALI Transient Negotiated).'),
    ('CTA', 'Corporate Travel Agency', 'CORP', 'Agency booking business travel.'),
    ('MICE', 'MICE / Event Agency', 'MICE', 'Agency organising meetings, incentives, conferences and events (USALI Group).'),
    ('PCO', 'Professional Congress Organiser', 'MICE', 'Organiser of congresses and conventions (USALI Group Association / Convention).'),
    ('LTA', 'Luxury Travel Agency', 'SPEC', 'Agency specialised in luxury travel.'),
    ('REL', 'Religious Travel Agency', 'SPEC', 'Agency specialised in religious travel, such as Umrah and Hajj.'),
    ('SPT', 'Sports Travel Agency', 'SPEC', 'Agency specialised in sports teams and events.'),
    ('AIR', 'Airline (crew and passengers)', 'TRN', 'Airline booking crew (often USALI Contract) or distressed passengers.'),
    ('CRU', 'Cruise Line', 'TRN', 'Cruise line booking passengers or crew.'),
    ('INT', 'Internal / House Source', 'INT', 'Bookings made by the hotel or company itself.'),
    ('OTH', 'Other Source', 'OTH', 'Other intermediaries.'),
    ('UKN', 'Unknown Source', 'OTH', 'Source not known. Map it to a source type.'),
]

DEFAULT_SOURCE_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Sources')


def get_default_source_structure():
    return list(DEFAULT_SOURCE_STRUCTURE)
