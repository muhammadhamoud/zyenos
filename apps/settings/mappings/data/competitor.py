"""
Built-in competitor codes (group -> category -> standard code).

Competitive sets are used to benchmark occupancy, ADR and RevPAR (as USALI defines them)
against comparable hotels.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'COMP': ('Competitors', 'Hotels the property competes with for the same guests.'),
    'PEER': ('Peer Group', 'Similar hotels used for benchmarking, not necessarily direct competitors.'),
}

CATEGORIES = {
    'PRI': ('Primary Competitors', 'COMP', 'The main competitive set.'),
    'SEC': ('Secondary Competitors', 'COMP', 'Aspirational and alternative competitors.'),
    'MKT': ('Market Competitors', 'COMP', 'Other hotels in the local market.'),
    'RTL': ('Retail Pricing Competitors', 'COMP', 'Hotels whose public rates are tracked.'),
    'PEER': ('Peer Group Competitors', 'PEER', 'Benchmark peer group.'),
}

CODES = [
    ('CSET', 'Competitive Set', 'PRI', 'Direct competitors of similar class, location and facilities, used for occupancy, ADR and RevPAR index.'),
    ('ASP', 'Aspirational Competitor', 'SEC', 'Hotels the property aims to match or outperform.'),
    ('ALT', 'Alternative Competitor', 'SEC', 'Hotels guests consider as an alternative, such as another class or area.'),
    ('LOC', 'Local Competitor', 'MKT', 'Other hotels in the immediate market.'),
    ('RPS', 'Retail Pricing Competitive Set', 'RTL', 'Hotels whose public (retail) rates are monitored for pricing.'),
    ('PGS', 'Peer Group Competitive Set', 'PEER', 'Peer hotels used to benchmark performance, such as the same brand or owner.'),
]

DEFAULT_COMPETITOR_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Competitors')


def get_default_competitor_structure():
    return list(DEFAULT_COMPETITOR_STRUCTURE)
