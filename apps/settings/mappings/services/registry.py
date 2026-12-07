"""
Declarative registry of mapping domains.

Each domain lists its models (group -> category -> mapping -> detail; missing levels are None),
its forms (generated for the standard domains) and, where Opera has the codes, the
opera.config source that `sync_opera_codes` reads to create the detail rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from apps.settings.mappings.services.guides import guide_for

from apps.settings.mappings.forms.hierarchy import (
    DayOfWeekGroupForm,
    DayOfWeekMappingForm,
    RateCodeDetailForm,
    build_hierarchy_forms,
    build_two_level_forms,
)
from apps.settings.mappings.models import (
    BookingSourceCategory, BookingSourceDetail, BookingSourceGroup, BookingSourceMapping,
    CompanyCategory, CompanyDetail, CompanyGroup, CompanyMapping,
    CompetitorCategory, CompetitorDetail, CompetitorGroup, CompetitorMapping,
    DayOfWeekGroup, DayOfWeekMapping,
    EventCategory, EventDetail, EventMapping,
    RevenueTypeCategory, RevenueTypeDetail, RevenueTypeMapping,
    TransactionCodeCategory, TransactionCodeDetail, TransactionCodeMapping,
    SpecialDayCategory, SpecialDayDetail, SpecialDayMapping,
    SpecialEventCategory, SpecialEventDetail, SpecialEventMapping,
    GuestCountryCategory, GuestCountryDetail, GuestCountryGroup, GuestCountryMapping,
    LoyaltyCategory, LoyaltyDetail, LoyaltyGroup, LoyaltyMapping,
    OriginCategory, OriginDetail, OriginGroup, OriginMapping,
    PackageCategory, PackageDetail, PackageGroup, PackageMapping,
    RateCodeDetail,
    RoomTypeCategory, RoomTypeDetail, RoomTypeGroup, RoomTypeMapping,
    SegmentCategory, SegmentDetail, SegmentGroup, SegmentMapping,
    SourceCategory, SourceDetail, SourceGroup, SourceMapping,
    TravelAgentCategory, TravelAgentDetail, TravelAgentGroup, TravelAgentMapping,
)


@dataclass(frozen=True)
class OperaSource:
    """
    Where a domain's source codes live in the Opera database.

    `table` is `schema.table`; `code` / `name` are row-level SQL expressions over its columns
    (the sync aggregates them per code). `extra` maps names to SQL expressions: a name that is
    a field of the detail model is written to that field (only when empty), any other name is
    kept in `metadata['opera']`. Identifiers here are code, never user input.
    """

    table: str
    code: str
    name: str
    extra: dict[str, str] = field(default_factory=dict)
    where: str = ''
    label: str = ''
    system: str = ''   # source system slug (rms, crs, ...); empty = the property's PMS (Opera or PMS)


@dataclass(frozen=True)
class MappingDomain:
    key: str
    label: str
    description: str
    color: str
    icon: str
    group_model: type | None = None
    category_model: type | None = None
    mapping_model: type | None = None
    detail_model: type | None = None
    group_form: type | None = None
    category_form: type | None = None
    mapping_form: type | None = None
    detail_form: type | None = None
    opera_source: OperaSource | None = None
    group_label: str = 'Group'   # what the top level is called on the pages ('Category' for two-level domains)

    @property
    def two_level(self) -> bool:
        """Category -> standard code <- Opera code (the category is the group_model)."""
        return self.group_model is not None and self.category_model is None and self.detail_model is not None

    def as_config(self) -> dict:
        """The dict shape the views and templates use."""
        c = self.color
        return {
            'key': self.key, 'label': self.label, 'description': self.description,
            'color': c, 'icon': self.icon, 'image': None,
            'has_group': self.group_model is not None,
            'has_category': self.category_model is not None,
            'has_mapping': self.mapping_model is not None,
            'has_details': self.detail_model is not None,
            'group_model': self.group_model, 'category_model': self.category_model,
            'mapping_model': self.mapping_model, 'detail_model': self.detail_model,
            'group_form': self.group_form, 'category_form': self.category_form,
            'mapping_form': self.mapping_form, 'detail_form': self.detail_form,
            'opera_source': self.opera_source,
            'group_label': self.group_label,
            'group_label_plural': 'Categories' if self.group_label == 'Category' else f'{self.group_label}s',
            'two_level': self.two_level,
            'card_border_class': f'hover:border-{c}-300 dark:hover:border-{c}-700',
            'card_ring_class': f'hover:ring-{c}-200 dark:hover:ring-{c}-800',
            'top_bar_class': f'bg-{c}-500',
            'progress_bar_class': f'bg-{c}-300 dark:bg-{c}-400',   # lighter than the accent line
            'guide': guide_for(self.key, self.label, self.description, manual=self.opera_source is None),   # the (?) on its card
            'icon_bg_class': f'bg-{c}-100 dark:bg-{c}-500/10',
            'icon_text_class': f'text-{c}-600 dark:text-{c}-400',
            'title_hover_class': f'group-hover:text-{c}-700 dark:group-hover:text-{c}-400',
            'arrow_hover_class': (
                f'group-hover:bg-{c}-50 group-hover:text-{c}-600 group-hover:border-{c}-300 '
                f'dark:group-hover:bg-{c}-500/10 dark:group-hover:text-{c}-400 dark:group-hover:border-{c}-700'
            ),
            'button_class': f'bg-{c}-500 dark:bg-{c}-400',
            'button_hover_class': f'hover:bg-{c}-600 dark:hover:bg-{c}-300',
        }


# Profiles without an Opera code (NAME.NAME_CODE) are kept, keyed by name until the extract
# carries the profile id everywhere: code 'NAME:<NAME IN CAPITALS>'.
NAME_KEY_PREFIX = 'NAME:'


def profile_source(prefix, *, label, extra=None):
    """OperaSource for a profile on reservation_daily (<prefix>_code / _name / _id)."""
    code, name = f'{prefix}_code', f'{prefix}_name'
    return OperaSource(
        'reservation.reservation_daily',
        f"coalesce(nullif(trim({code}), ''), '{NAME_KEY_PREFIX}' || upper(trim({name})))",
        name,
        where=f"coalesce(nullif(trim({code}), ''), nullif(trim({name}), '')) is not null",
        label=label,
        extra={**(extra or {}), 'profile_id': f'{prefix}_id'},
    )


def standard_domain(key, label, description, color, icon, models, *, opera_source=None, detail_extra_fields=()):
    group, category, mapping, detail = models
    forms = build_hierarchy_forms(group, category, mapping, detail, detail_extra_fields=detail_extra_fields)
    return MappingDomain(
        key=key, label=label, description=description, color=color, icon=icon,
        group_model=group, category_model=category, mapping_model=mapping, detail_model=detail,
        group_form=forms[0], category_form=forms[1], mapping_form=forms[2], detail_form=forms[3],
        opera_source=opera_source,
    )


def two_level_domain(key, label, description, color, icon, models, *, opera_source=None):
    """Category -> standard code <- Opera code (see models/operations.py)."""
    category, mapping, detail = models
    forms = build_two_level_forms(category, mapping, detail)
    return MappingDomain(
        key=key, label=label, description=description, color=color, icon=icon,
        group_model=category, mapping_model=mapping, detail_model=detail,
        group_form=forms[0], mapping_form=forms[2], detail_form=forms[3],
        opera_source=opera_source, group_label='Category',
    )


DOMAINS: list[MappingDomain] = [
    standard_domain(
        'segmentations', 'Segmentation', 'Market codes grouped into standard segments, categories and groups.',
        'orange', 'fas fa-layer-group', (SegmentGroup, SegmentCategory, SegmentMapping, SegmentDetail),
        opera_source=OperaSource('config.market_codes', 'market_code', 'description', label='PMS market codes',
                                 extra={'parent_market_code': 'parent_market_code'}),
    ),
    standard_domain(
        'room-types', 'Room Type', 'Room categories mapped to standard room types.',
        'sky', 'fas fa-bed', (RoomTypeGroup, RoomTypeCategory, RoomTypeMapping, RoomTypeDetail),
        detail_extra_fields=('room_category', 'room_class', 'number_of_rooms'),
        opera_source=OperaSource(
            'config.room_category', "coalesce(nullif(label, ''), room_category)", "coalesce(short_description, long_description)",
            label='PMS room categories',
            extra={
                'room_category': "case when room_category ~ '^[0-9]+$' then room_category::bigint end",
                'room_class': 'room_class', 'number_of_rooms': 'number_rooms', 'description': 'long_description',
            },
        ),
    ),
    standard_domain(
        'packages', 'Package', 'Products (packages) mapped to standard package types.',
        'emerald', 'fas fa-box-open', (PackageGroup, PackageCategory, PackageMapping, PackageDetail),
        opera_source=OperaSource('config.resort_products', 'product', 'description', label='PMS products'),
    ),
    MappingDomain(
        key='rate-codes', label='Rate Code',
        description='Rate codes linked to their market segment and booking source.',
        color='violet', icon='fas fa-tags',
        detail_model=RateCodeDetail, detail_form=RateCodeDetailForm,
        opera_source=OperaSource('config.rate_header', 'rate_code', 'description', label='PMS rate codes',
                                 extra={'market_code': 'market_code', 'source_code': 'source_code', 'rate_category': 'rate_category',
                                        'commission_code': 'commission_code', 'commissionable': 'upper(commission_yn)'}),
    ),
    # Names follow the PMS screens: Origin = the PMS channel codes (the sales office or team that brought the
    # booking), Booking Source = the PMS origins of booking (source codes: GDS, web, phone, walk-in, ...). The domain
    # keys and models keep their first names (booking-sources / BookingSource* hold the channel codes, origins /
    # Origin* the source codes), so URLs, tables and saved mappings are unchanged.
    standard_domain(
        'booking-sources', 'Origin', 'PMS channel codes (the sales office or team that brought the booking) mapped to standard origins.',
        'rose', 'fas fa-network-wired', (BookingSourceGroup, BookingSourceCategory, BookingSourceMapping, BookingSourceDetail),
        opera_source=OperaSource('config.channel_codes', 'channel_code', 'description', label='PMS channel codes'),
    ),
    standard_domain(
        'origins', 'Booking Source', 'PMS origins of booking (source codes: GDS, web, phone, walk-in, ...) mapped to standard booking sources.',
        'teal', 'fas fa-route', (OriginGroup, OriginCategory, OriginMapping, OriginDetail),
        opera_source=OperaSource('config.origins_of_booking', 'source_code', 'description', label='PMS origins of booking',
                                 extra={'parent_source_code': 'parent_source_code'}),
    ),
    standard_domain(
        'guest-countries', 'Guest Country', 'Guest countries grouped into standard regions and markets.',
        'amber', 'fas fa-globe', (GuestCountryGroup, GuestCountryCategory, GuestCountryMapping, GuestCountryDetail),
        opera_source=OperaSource('config.country', 'country_code', 'country_name', label='PMS countries',
                                 extra={'region_code': 'region_code'}),
    ),
    standard_domain(
        'loyalties', 'Loyalty', 'Membership levels mapped to standard loyalty tiers.',
        'pink', 'fas fa-crown', (LoyaltyGroup, LoyaltyCategory, LoyaltyMapping, LoyaltyDetail),
        opera_source=OperaSource('config.membership_levels', "membership_type || '-' || membership_level", 'description',
                                 label='PMS membership levels', extra={'membership_type': 'membership_type', 'membership_level': 'membership_level'}),
    ),
    standard_domain(
        'travel-agents', 'Travel Agent', 'Travel agent profiles on reservations mapped to standard agents.',
        'cyan', 'fas fa-plane-departure', (TravelAgentGroup, TravelAgentCategory, TravelAgentMapping, TravelAgentDetail),
        opera_source=profile_source('travel_agent', label='Travel agent profiles on reservations (TRAVEL_AGENT_ID)',
                                    extra={'industry_code': 'travel_agent_industry_code'}),
    ),
    standard_domain(
        'sources', 'Source', 'Source profiles on reservations (wholesalers, tour operators) mapped to standard sources.',
        'indigo', 'fas fa-handshake', (SourceGroup, SourceCategory, SourceMapping, SourceDetail),
        opera_source=profile_source('source', label='Source profiles on reservations (SOURCE_ID)'),
    ),
    standard_domain(
        'companies', 'Company', 'Company profiles on reservations mapped to standard accounts.',
        'blue', 'fas fa-building', (CompanyGroup, CompanyCategory, CompanyMapping, CompanyDetail),
        opera_source=OperaSource('reservation.reservation_daily', 'company_id', 'company_name',
                                 where='company_id is not null', label='Companies on reservations (PMS profile id)'),
    ),
    standard_domain(
        'competitors', 'Competitor', 'Competitor hotels (maintained manually).',
        'red', 'fas fa-trophy', (CompetitorGroup, CompetitorCategory, CompetitorMapping, CompetitorDetail),
    ),
    two_level_domain(
        'events', 'Event', 'Catering event types grouped into standard events and categories.',
        'pink', 'fas fa-glass-cheers', (EventCategory, EventMapping, EventDetail),
        opera_source=OperaSource('config.event_types', 'event_type', 'description', label='PMS event types',
                                 extra={'meal_type': 'meal_type', 'coverable': 'coverable_yn'}),
    ),
    two_level_domain(
        'revenue-types', 'Revenue Type', 'Catering revenue types grouped into standard revenue types and categories.',
        'emerald', 'fas fa-coins', (RevenueTypeCategory, RevenueTypeMapping, RevenueTypeDetail),
        opera_source=OperaSource('config.revenue_types', 'rev_type', 'description', label='PMS revenue types',
                                 extra={'revenue_group': 'rev_group', 'fb_class': 'fb_class'}),
    ),
    two_level_domain(
        'transaction-codes', 'Transaction Code', 'Transaction codes grouped into standard revenue, tax and payment codes.',
        'blue', 'fas fa-receipt', (TransactionCodeCategory, TransactionCodeMapping, TransactionCodeDetail),
        opera_source=OperaSource('config.trx_codes', 'trx_code', 'description', label='PMS transaction codes',
                                 extra={'trx_code_type': 'trx_code_type', 'tax_inclusive': 'tax_inclusive_yn'}),
    ),
    two_level_domain(
        'special-days', 'Special Day', 'Public holidays, religious days, school holidays and seasons, with their dates (maintained by hand). Used by the system forecast.',
        'teal', 'fas fa-star', (SpecialDayCategory, SpecialDayMapping, SpecialDayDetail),
    ),
    two_level_domain(
        'special-events', 'Special Event', 'City events (exhibitions, sports, festivals) with their dates (maintained by hand). Used by the system forecast.',
        'violet', 'fas fa-calendar-check', (SpecialEventCategory, SpecialEventMapping, SpecialEventDetail),
    ),
    MappingDomain(
        key='day-of-week', label='Day of Week', description='Weekday / weekend definitions (maintained manually).',
        color='indigo', icon='fas fa-calendar-day',
        group_model=DayOfWeekGroup, mapping_model=DayOfWeekMapping,
        group_form=DayOfWeekGroupForm, mapping_form=DayOfWeekMappingForm,
    ),
]

DOMAINS_BY_KEY: dict[str, MappingDomain] = {domain.key: domain for domain in DOMAINS}
MAPPING_DOMAIN_REGISTRY: dict[str, dict] = {domain.key: domain.as_config() for domain in DOMAINS}


def get_mapping_domain(domain_key: str) -> dict:
    """Config dict for a domain; raises KeyError for an unknown key."""
    return dict(MAPPING_DOMAIN_REGISTRY[domain_key])
