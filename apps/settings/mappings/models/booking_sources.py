from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class BookingSourceGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_booking_sources_groups'
        verbose_name = 'Booking Source group'


class BookingSourceCategory(MappingCategoryBase):
    group = models.ForeignKey(BookingSourceGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_booking_sources_categories'
        verbose_name = 'Booking Source category'
        verbose_name_plural = 'Booking Source categories'


class BookingSourceMapping(StandardCodeBase):
    category = models.ForeignKey(BookingSourceCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_booking_sources_mappings'
        verbose_name = 'Booking Source mapping'


class BookingSourceDetail(SourceMappingBase):
    mapping = models.ForeignKey(BookingSourceMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_booking_source_details'
        verbose_name = 'Booking Source detail'
