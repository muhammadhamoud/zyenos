# apps/settings/mappings/data/source.py
#
# Built-in standard hierarchy shared by the Source domain (source profiles on reservations,
# Opera SOURCE_ID) and the Travel Agent domain (TRAVEL_AGENT_ID): in Opera both are the same kinds
# of companies (tour operators, DMCs, wholesalers, bed banks, OTAs, TMCs, ...), so both domains use
# this one list and report alike. travel_agency.py takes its list from here: edit it only here.
#
# Seeded through DEFAULT_SEED_REGISTRY["source"] and ["travel_agency"] (services/default_registry.py):
#   python manage.py seed_mapping_defaults --property-code STANDARD --domain source travel_agency

DEFAULT_SOURCE_STRUCTURE = [
    # Leisure distribution
    {
        "mapping_code": "TOUR_OP",
        "mapping_name": "Tour Operator",
        "category_code": "TOP",
        "category_name": "Tour Operators",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },
    {
        "mapping_code": "INBOUND_TO",
        "mapping_name": "Inbound Tour Operator",
        "category_code": "TOP",
        "category_name": "Tour Operators",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },
    {
        "mapping_code": "PKG_OP",
        "mapping_name": "Package Holiday Operator",
        "category_code": "TOP",
        "category_name": "Tour Operators",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },
    {
        "mapping_code": "RETAIL_TA",
        "mapping_name": "Retail Travel Agency",
        "category_code": "RET",
        "category_name": "Retail Travel Agencies",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },
    {
        "mapping_code": "DMC",
        "mapping_name": "Destination Management Company",
        "category_code": "DMC",
        "category_name": "Destination Services",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },
    {
        "mapping_code": "GROUND",
        "mapping_name": "Ground Handler / Transfer Company",
        "category_code": "DMC",
        "category_name": "Destination Services",
        "group_code": "LEI",
        "group_name": "Leisure Travel",
    },

    # Wholesale distribution
    {
        "mapping_code": "WHOLESALE_TA",
        "mapping_name": "Wholesale Travel Agency",
        "category_code": "WHO",
        "category_name": "Wholesalers",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },
    {
        "mapping_code": "WHO_STATIC",
        "mapping_name": "Static Wholesaler (contracted rates)",
        "category_code": "WHO",
        "category_name": "Wholesalers",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },
    {
        "mapping_code": "WHO_DYN",
        "mapping_name": "Dynamic Wholesaler (dynamic rates)",
        "category_code": "WHO",
        "category_name": "Wholesalers",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },
    {
        "mapping_code": "BEDBANK",
        "mapping_name": "Bed Bank",
        "category_code": "B2B",
        "category_name": "Bed Banks & B2B Platforms",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },
    {
        "mapping_code": "B2B",
        "mapping_name": "B2B Booking Platform",
        "category_code": "B2B",
        "category_name": "Bed Banks & B2B Platforms",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },
    {
        "mapping_code": "CONSOL",
        "mapping_name": "Consolidator",
        "category_code": "B2B",
        "category_name": "Bed Banks & B2B Platforms",
        "group_code": "WHL",
        "group_name": "Wholesale Distribution",
    },

    # Online
    {
        "mapping_code": "OTA",
        "mapping_name": "Online Travel Agency",
        "category_code": "OTA",
        "category_name": "Online Travel Agencies",
        "group_code": "DIG",
        "group_name": "Digital Travel Channels",
    },
    {
        "mapping_code": "META",
        "mapping_name": "Metasearch Travel Platform",
        "category_code": "OTA",
        "category_name": "Online Travel Agencies",
        "group_code": "DIG",
        "group_name": "Digital Travel Channels",
    },

    # Business travel
    {
        "mapping_code": "TMC",
        "mapping_name": "Travel Management Company",
        "category_code": "CORP",
        "category_name": "Corporate Travel",
        "group_code": "BUS",
        "group_name": "Business Travel",
    },
    {
        "mapping_code": "CORP_TA",
        "mapping_name": "Corporate Travel Agency",
        "category_code": "CORP",
        "category_name": "Corporate Travel",
        "group_code": "BUS",
        "group_name": "Business Travel",
    },
    {
        "mapping_code": "MICE",
        "mapping_name": "MICE / Event Agency",
        "category_code": "MICE",
        "category_name": "Meetings & Events",
        "group_code": "BUS",
        "group_name": "Business Travel",
    },
    {
        "mapping_code": "PCO",
        "mapping_name": "Professional Congress Organiser",
        "category_code": "MICE",
        "category_name": "Meetings & Events",
        "group_code": "BUS",
        "group_name": "Business Travel",
    },

    # Specialized and partners
    {
        "mapping_code": "LUX_TA",
        "mapping_name": "Luxury Travel Agency",
        "category_code": "SPEC",
        "category_name": "Specialized Travel",
        "group_code": "SPC",
        "group_name": "Specialized Travel Services",
    },
    {
        "mapping_code": "UMRAH",
        "mapping_name": "Religious Travel Agency",
        "category_code": "SPEC",
        "category_name": "Specialized Travel",
        "group_code": "SPC",
        "group_name": "Specialized Travel Services",
    },
    {
        "mapping_code": "SPORT",
        "mapping_name": "Sports Travel Agency",
        "category_code": "SPEC",
        "category_name": "Specialized Travel",
        "group_code": "SPC",
        "group_name": "Specialized Travel Services",
    },
    {
        "mapping_code": "AIRLINE",
        "mapping_name": "Airline (crew and passengers)",
        "category_code": "TRN",
        "category_name": "Transport Partners",
        "group_code": "SPC",
        "group_name": "Specialized Travel Services",
    },
    {
        "mapping_code": "CRUISE",
        "mapping_name": "Cruise Line",
        "category_code": "TRN",
        "category_name": "Transport Partners",
        "group_code": "SPC",
        "group_name": "Specialized Travel Services",
    },

    # Internal and other
    {
        "mapping_code": "INTERNAL",
        "mapping_name": "Internal / House Source",
        "category_code": "INT",
        "category_name": "Internal",
        "group_code": "OTH",
        "group_name": "Other Sources",
    },
    {
        "mapping_code": "OTH_SRC",
        "mapping_name": "Other Source",
        "category_code": "OTH",
        "category_name": "Other",
        "group_code": "OTH",
        "group_name": "Other Sources",
    },
    {
        "mapping_code": "UKN",
        "mapping_name": "Unknown Source",
        "category_code": "OTH",
        "category_name": "Other",
        "group_code": "OTH",
        "group_name": "Other Sources",
    },
]


def get_default_source_structure():
    return list(DEFAULT_SOURCE_STRUCTURE)
