from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase

# Source profiles on reservations (Opera RESERVATION_DAILY_ELEMENT_NAME.SOURCE_ID, NAME_TYPE 'S'),
# e.g. wholesalers booked as the reservation's source. Not the same as Booking Source (origins of booking) or Origin (channel codes).


class SourceGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_sources_groups'
        verbose_name = 'Source group'


class SourceCategory(MappingCategoryBase):
    group = models.ForeignKey(SourceGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_sources_categories'
        verbose_name = 'Source category'
        verbose_name_plural = 'Source categories'


class SourceMapping(StandardCodeBase):
    category = models.ForeignKey(SourceCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_sources_mappings'
        verbose_name = 'Source mapping'


class SourceDetail(SourceMappingBase):
    mapping = models.ForeignKey(SourceMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_source_details'
        verbose_name = 'Source detail'
