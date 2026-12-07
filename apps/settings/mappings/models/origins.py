from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase

# Shown as *Booking Source*: the PMS origins of booking (config.origins_of_booking.source_code). The models keep
# their first name (Origin*) so tables and saved mappings stay; see services/registry.py.


class OriginGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_origins_groups'
        verbose_name = 'Booking Source group'


class OriginCategory(MappingCategoryBase):
    group = models.ForeignKey(OriginGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_origins_categories'
        verbose_name = 'Booking Source category'
        verbose_name_plural = 'Booking Source categories'


class OriginMapping(StandardCodeBase):
    category = models.ForeignKey(OriginCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_origins_mappings'
        verbose_name = 'Booking Source mapping'


class OriginDetail(SourceMappingBase):
    mapping = models.ForeignKey(OriginMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_origin_details'
        verbose_name = 'Booking Source detail'
