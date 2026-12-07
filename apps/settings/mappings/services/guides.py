"""
The quick guide behind the (?) icon on each card of Settings > Mappings (Angular overview and the Django page):
what the mapping type does, how it is used, and what the user has to do. Keyed by the domain key (registry.py).
Plain sentences, short enough for a hover card. A type without an entry gets a guide built from its description.
"""

from __future__ import annotations

# The steps every PMS-fed mapping type shares (sync, then map, then review).
_SYNCED = ('Press the sync button (circular arrows) to read the codes from the PMS data. Then open Map codes and give '
           'every source code a standard code; the Unmapped and To review chips take you to what is left.')
_MANUAL = 'There is no PMS list to sync: add the standard codes yourself on Map codes, or load them from Excel.'

GUIDES: dict[str, dict[str, str]] = {
    'segmentations': {
        'what': 'Groups the PMS market codes into standard segments (code), categories and groups, so every property reports the same segments.',
        'how': 'Revenue, room nights and ADR by segment in the Dashboard, the Power BI reports, budget and forecast all use the standard segment, not the property\'s own market code.',
        'todo': _SYNCED + ' Use Hierarchy to check the group > category > segment tree.',
    },
    'room-types': {
        'what': 'Maps each property\'s room categories to standard room types (Standard, Deluxe, Suite, ...).',
        'how': 'Room-type reports and comparisons between hotels use the standard type, so a "DKNG" in one hotel and a "KING" in another count as the same room.',
        'todo': _SYNCED,
    },
    'packages': {
        'what': 'Maps the PMS products (packages such as breakfast or dinner add-ons) to standard package types.',
        'how': 'Package and F&B inclusion reports group revenue by the standard package type across properties.',
        'todo': _SYNCED + ' Export to Excel is handy to map many packages at once.',
    },
    'rate-codes': {
        'what': 'Links every rate code to its market segment and booking source, and to a standard rate code.',
        'how': 'Rate-level reports and the segment of a booking without a market code use these links. A property has thousands of rate codes, so the Excel export leaves them out unless you tick them.',
        'todo': _SYNCED + ' Check that each rate code points at the right segment.',
    },
    'booking-sources': {
        'what': 'Origin: maps the PMS channel codes (the sales office or team that brought the booking: property sales, global sales, national sales offices, reservations, ...) to standard origins.',
        'how': 'Sales reports compare the business each sales team brings in with what it costs (USALI Sales & Marketing).',
        'todo': _SYNCED,
    },
    'origins': {
        'what': 'Booking Source: maps the PMS origins of booking (source codes: GDS, brand website, OTA, phone, walk-in, ...) to standard booking sources. Rate codes point at one.',
        'how': 'Distribution reports (production by source, direct vs indirect mix and channel cost) use the standard booking source.',
        'todo': _SYNCED,
    },
    'guest-countries': {
        'what': 'Groups guest countries into standard regions and markets.',
        'how': 'Source-market reports (nationality, region) and the guest-country filters use the standard region.',
        'todo': _SYNCED + ' Most countries are mapped by the standard set; check the ones still unmapped.',
    },
    'loyalties': {
        'what': 'Maps the membership types and levels on reservations to standard loyalty tiers.',
        'how': 'Loyalty reports (member share, production by tier) compare brands on the standard tier.',
        'todo': _SYNCED,
    },
    'travel-agents': {
        'what': 'Maps the travel agent profiles on reservations to standard agents, so one agency with several profiles counts once.',
        'how': 'Account production reports (top agents, production by agent) group by the standard agent.',
        'todo': _SYNCED + ' Map new profiles regularly: they appear as agents book.',
    },
    'sources': {
        'what': 'Maps source profiles on reservations (wholesalers, tour operators) to standard sources.',
        'how': 'Wholesale and tour operator production reports group by the standard source.',
        'todo': _SYNCED + ' Map new profiles regularly: they appear as bookings come in.',
    },
    'companies': {
        'what': 'Maps the company profiles on reservations to standard accounts, so one company with several profiles counts once.',
        'how': 'Corporate account reports (top accounts, production by account) group by the standard account.',
        'todo': _SYNCED + ' Map new profiles regularly.',
    },
    'competitors': {
        'what': 'The competitor hotels of each property, kept by hand.',
        'how': 'Competitive set comparisons and reports that show a property against its competitors.',
        'todo': _MANUAL + ' Keep the list up to date when the competitive set changes.',
    },
    'events': {
        'what': 'Groups the catering event types (wedding, conference, ...) into standard events and categories.',
        'how': 'Catering and events reports compare event business on the standard event type.',
        'todo': _SYNCED,
    },
    'revenue-types': {
        'what': 'Groups the catering revenue types into standard revenue types and categories (food, beverage, rental, ...).',
        'how': 'Catering revenue reports split revenue by the standard revenue type.',
        'todo': _SYNCED,
    },
    'transaction-codes': {
        'what': 'Groups the PMS transaction codes into standard revenue, tax and payment codes.',
        'how': 'Revenue reports read room, F&B, other revenue, taxes and payments through these codes. Thousands per property, so the Excel export leaves them out unless you tick them.',
        'todo': _SYNCED + ' Unmapped revenue codes mean revenue missing from the totals: map them first.',
    },
    'special-days': {
        'what': 'Days that are not normal business: holidays, closures and market disruptions.',
        'how': 'The system forecast leaves disruptions out of what it learns from, and the reports and calendar mark the days.',
        'todo': _MANUAL + ' Add holidays ahead of time, and closures or disruptions as they happen.',
    },
    'special-events': {
        'what': 'Events in the market that move demand: exhibitions, concerts, sports, festivals.',
        'how': 'The forecast and the pace reports take them into account; the calendar shows them next to the figures.',
        'todo': _MANUAL + ' Add the events of your city with their dates; check estimated dates when they are confirmed.',
    },
    'day-of-week': {
        'what': 'How the days of the week are grouped (weekdays, weekend) for each property, as weekends differ by country.',
        'how': 'Day-of-week and weekday / weekend splits in the reports, budget and forecast.',
        'todo': 'Check that the weekend days are right for the property\'s country; change them on Map codes if not.',
    },
}

# The two cards that are not mapping types.
EXCHANGE_GUIDE = {
    'what': 'Exchange rate tables that convert each property\'s currency into USD, EUR, constant USD or any other currency, month by month.',
    'how': 'Reports and the Dashboard show amounts of several properties in one currency with these rates; each portfolio can use its own table.',
    'todo': 'Open the rates and keep the months up to date (by hand or from the Excel template). Add a currency under Currencies when a new property brings one.',
}
COPY_GUIDE = {
    'what': 'Copies one property\'s standard codes and mappings to other properties.',
    'how': 'A new hotel of the same brand starts with the mappings of one that is already done, instead of from nothing.',
    'todo': 'Choose the property to copy from and the ones to copy to, and the mapping types. Existing mappings are kept; check the result on each type.',
}


def guide_for(key: str, label: str = '', description: str = '', manual: bool = False) -> dict[str, str]:
    """The guide of a mapping type (a generic one built from its description if it has no entry)."""
    if key in GUIDES:
        return GUIDES[key]
    return {
        'what': description or f'{label} codes mapped to standard codes.',
        'how': f'Reports that compare properties use the standard {label.lower() or "code"}, not each property\'s own code.',
        'todo': _MANUAL if manual else _SYNCED,
    }
