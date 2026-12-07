"""
Built-in market segments (group -> category -> standard segment).

USALI (11th edition) splits Rooms revenue into Transient, Group, Contract and Other rooms
revenue. Transient is business of fewer than 10 rooms a night; Group is 10 or more rooms a night
booked together under one contract. Complimentary and house-use rooms earn no revenue: USALI
reports them separately and does not count them as rooms sold.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'GRP': ('Group', 'USALI Group: 10 or more rooms a night booked together under one contract or block.'),
    'COM': ('Complimentary', 'Rooms occupied with no room revenue. USALI: reported separately, not counted as rooms sold.'),
    'CON': ('Contract', 'USALI Contract: rooms sold to one organisation for an extended period at a fixed rate, such as airline crew.'),
    'TRA': ('Transient', 'USALI Transient: individuals and groups of fewer than 10 rooms a night.'),
    'ORV': ('Other Revenue', 'USALI Other rooms revenue: room revenue not tied to a room night, such as no-shows, attrition and rebates.'),
    'UKN': ('Unknown', 'Not yet classified. Map these codes to a segment so they are reported correctly.'),
}

CATEGORIES = {
    'GRP': ('Group', 'GRP', 'All group business.'),
    'COM': ('Complimentary', 'COM', 'Complimentary and house-use rooms.'),
    'CON': ('Contract', 'CON', 'Long-term contracts.'),
    'RED': ('Retail Discount', 'TRA', 'USALI Transient Discount: public rates below retail, with restrictions.'),
    'PKG': ('Packages', 'TRA', 'Rates bundled with other services. USALI: only the room part stays in Rooms revenue.'),
    'ADP': ('Prepay', 'TRA', 'Non-refundable advance purchase rates (USALI Transient Discount).'),
    'RET': ('Retail', 'TRA', 'USALI Transient Retail: the best available or rack rate, unrestricted and open to the public.'),
    'GOV': ('Government', 'TRA', 'USALI Transient Qualified: individual government and military travellers at government rates.'),
    'NEG': ('Negotiated', 'TRA', 'USALI Transient Negotiated: rates agreed with a company or organisation for its travellers.'),
    'WHO': ('Wholesale', 'TRA', 'USALI Transient Wholesale: rooms sold through wholesalers and tour operators, usually at net rates.'),
    'OTH': ('Other Discount', 'TRA', 'USALI Transient Qualified: rates for people who qualify through an affiliation, such as staff or members.'),
    'LOY': ('Loyalty Redemption', 'TRA', 'Rooms paid with loyalty points (USALI Transient Qualified).'),
    'ORV': ('Other Revenue', 'ORV', 'USALI Other rooms revenue.'),
    'UKN': ('Unknown', 'UKN', 'Not yet classified.'),
}

CODES = [
    ('GCO', 'Group Corporate', 'GRP', 'USALI Group Corporate: groups from companies, such as meetings, training and incentives.'),
    ('GAS', 'Group Association', 'GRP', 'USALI Group Association / Convention: groups from professional, trade and other associations.'),
    ('GOT', 'Group Other', 'GRP', 'USALI Other Group, including SMERF (social, military, educational, religious, fraternal) and weddings.'),
    ('GWH', 'Group Tour series / Wholesale', 'GRP', 'USALI Group Tour / Wholesalers: series and tour groups booked through tour operators and wholesalers.'),
    ('GGO', 'Group Government', 'GRP', 'USALI Group Government: groups from government bodies at government rates.'),
    ('GSP', 'Group Sport', 'GRP', 'Sports teams and event groups (USALI Other Group).'),
    ('GMP', 'Group Complimentary', 'COM', 'Free rooms given to a group, such as one in 20. USALI: not counted as rooms sold.'),
    ('CMP', 'Complimentary', 'COM', 'Free rooms given to guests for marketing or service recovery. USALI: not counted as rooms sold.'),
    ('HUS', 'House Use', 'COM', 'Rooms used by the hotel itself, such as for staff or offices. USALI: not counted as rooms sold.'),
    ('CON', 'Contract', 'CON', 'USALI Contract: rooms contracted to one organisation for an extended period, such as airline crew.'),
    ('DISD', 'Discount Deep > 20%', 'RED', 'USALI Transient Discount: public discounted rates more than 20% below retail.'),
    ('DISM', 'Discount Medium < 20%', 'RED', 'USALI Transient Discount: public discounted rates up to 20% below retail.'),
    ('PKG', 'Value Added Packages', 'PKG', 'Transient rates bundled with meals or other services. USALI: the room part stays in Rooms revenue, the rest is allocated.'),
    ('ADP', 'Prepay', 'ADP', 'Non-refundable rates paid in advance (USALI Transient Discount).'),
    ('BEN', 'Best Flexible Rate', 'RET', 'USALI Transient Retail: best available rate, flexible and open to the public.'),
    ('GOV', 'Government', 'GOV', 'USALI Transient Qualified: individual government and military travellers.'),
    ('NEGL', 'Negotiated Global (LRA)', 'NEG', 'USALI Transient Negotiated: global corporate rates with last-room availability.'),
    ('NEGN', 'Negotiated Global (NLRA)', 'NEG', 'USALI Transient Negotiated: global corporate rates without last-room availability.'),
    ('NELL', 'Negotiated Local (LRA)', 'NEG', 'USALI Transient Negotiated: local corporate rates with last-room availability.'),
    ('NELN', 'Negotiated Local (NLRA)', 'NEG', 'USALI Transient Negotiated: local corporate rates without last-room availability.'),
    ('NLS', 'Negotiated Long Stayer', 'NEG', 'USALI Transient Negotiated: negotiated rates for long stays that are not a Contract.'),
    ('WHD', 'Wholesale Dynamic', 'WHO', 'USALI Transient Wholesale: wholesale rates that move with the public rate.'),
    ('WHO', 'Wholesale Static', 'WHO', 'USALI Transient Wholesale: fixed contracted net rates for a season.'),
    ('ODC', 'Other Discount', 'OTH', 'USALI Transient Qualified: other qualified discounts, such as AAA or seniors.'),
    ('EMP', 'Employees/Friends/Family', 'OTH', 'USALI Transient Qualified: employee, friends and family rates.'),
    ('LOY', 'Loyalty Redemption', 'LOY', 'Rooms paid with loyalty points (USALI Transient Qualified).'),
    ('QUA', 'Qualified Others', 'OTH', 'USALI Transient Qualified: other rates that need an affiliation or membership.'),
    ('REB', 'Rebates Revenue', 'ORV', 'USALI Other rooms revenue: rebates and allowances on room revenue.'),
    ('ONR', 'Other Non-Revenue', 'ORV', 'Room nights or adjustments with no room revenue.'),
    ('ORR', 'Other Room Revenue', 'ORV', 'USALI Other rooms revenue: no-show, cancellation, attrition, day-use and late check-out fees.'),
    ('UKN', 'Unknown', 'UKN', 'Market code not yet mapped. Map it to a segment.'),
]

DEFAULT_SEGMENT_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Segments',
                                      code_key='segment_code', name_key='segment_name')
