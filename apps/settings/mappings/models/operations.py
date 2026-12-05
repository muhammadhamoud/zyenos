"""
Two-level mapping domains for the rest of the Opera configuration: events, revenue types and
transaction codes.

    Category  ->  Mapping (standard code)  <-  Detail (Opera code)

There is no group above the category. The category sits in the `group` slot of the generic
hierarchy code (a mapping's parent field is `group`), so lists, hierarchy, copy, standard
mappings and the setup workbook work unchanged; the pages call it "Category" (registry
`group_label`).
"""

from django.db import models

from apps.settings.mappings.models.base import MappingGroupBase, SourceMappingBase


# ---------------------------------------------------------------- events (config.event_types)

class EventCategory(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_events_categories'
        verbose_name = 'Event category'
        verbose_name_plural = 'Event categories'


class EventMapping(MappingGroupBase):
    group = models.ForeignKey(EventCategory, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='mappings', verbose_name='category')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_events_mappings'
        verbose_name = 'Event mapping'


class EventDetail(SourceMappingBase):
    mapping = models.ForeignKey(EventMapping, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='details', verbose_name='standard event')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_event_details'
        verbose_name = 'Event detail'


# ---------------------------------------------------------------- revenue types (config.revenue_types)

class RevenueTypeCategory(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_revenue_types_categories'
        verbose_name = 'Revenue type category'
        verbose_name_plural = 'Revenue type categories'


class RevenueTypeMapping(MappingGroupBase):
    group = models.ForeignKey(RevenueTypeCategory, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='mappings', verbose_name='category')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_revenue_types_mappings'
        verbose_name = 'Revenue type mapping'


class RevenueTypeDetail(SourceMappingBase):
    mapping = models.ForeignKey(RevenueTypeMapping, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='details', verbose_name='standard revenue type')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_revenue_type_details'
        verbose_name = 'Revenue type detail'


# ---------------------------------------------------------------- transaction codes (config.trx_codes)

class TransactionCodeCategory(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_transaction_codes_categories'
        verbose_name = 'Transaction code category'
        verbose_name_plural = 'Transaction code categories'


class TransactionCodeMapping(MappingGroupBase):
    group = models.ForeignKey(TransactionCodeCategory, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='mappings', verbose_name='category')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_transaction_codes_mappings'
        verbose_name = 'Transaction code mapping'


class TransactionCodeDetail(SourceMappingBase):
    mapping = models.ForeignKey(TransactionCodeMapping, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='details', verbose_name='standard transaction code')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_transaction_code_details'
        verbose_name = 'Transaction code detail'


# ---------------------------------------------------------------- calendars for the forecast (maintained by hand)
# Category -> standard day / event -> occurrence (detail: code, name, effective_from .. effective_to).
# The system forecast reads the occurrences as features (apps/planning/forecast/calendar.py).

class SpecialDayCategory(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_special_days_categories'
        verbose_name = 'Special day category'
        verbose_name_plural = 'Special day categories'


class SpecialDayMapping(MappingGroupBase):
    group = models.ForeignKey(SpecialDayCategory, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='mappings', verbose_name='category')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_special_days_mappings'
        verbose_name = 'Special day'


class SpecialDayDetail(SourceMappingBase):
    mapping = models.ForeignKey(SpecialDayMapping, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='details', verbose_name='special day')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_special_day_details'
        verbose_name = 'Special day date'


class SpecialEventCategory(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_special_events_categories'
        verbose_name = 'Special event category'
        verbose_name_plural = 'Special event categories'


class SpecialEventMapping(MappingGroupBase):
    group = models.ForeignKey(SpecialEventCategory, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='mappings', verbose_name='category')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_special_events_mappings'
        verbose_name = 'Special event'


class SpecialEventDetail(SourceMappingBase):
    mapping = models.ForeignKey(SpecialEventMapping, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='details', verbose_name='special event')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_special_event_details'
        verbose_name = 'Special event date'
