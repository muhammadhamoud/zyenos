from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase

# Shown as *Origin*: the PMS channel codes (config.channel_codes). The models keep their first name (BookingSource*)
# so tables and saved mappings stay; see services/registry.py.


class BookingSourceGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_booking_sources_groups'
        verbose_name = 'Origin group'


class BookingSourceCategory(MappingCategoryBase):
    group = models.ForeignKey(BookingSourceGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_booking_sources_categories'
        verbose_name = 'Origin category'
        verbose_name_plural = 'Origin categories'


class BookingSourceMapping(StandardCodeBase):
    category = models.ForeignKey(BookingSourceCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_booking_sources_mappings'
        verbose_name = 'Origin mapping'


class BookingSourceDetail(SourceMappingBase):
    mapping = models.ForeignKey(BookingSourceMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_booking_source_details'
        verbose_name = 'Origin detail'
