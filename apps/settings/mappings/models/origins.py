from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class OriginGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_origins_groups'
        verbose_name = 'Origin group'


class OriginCategory(MappingCategoryBase):
    group = models.ForeignKey(OriginGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_origins_categories'
        verbose_name = 'Origin category'
        verbose_name_plural = 'Origin categories'


class OriginMapping(StandardCodeBase):
    category = models.ForeignKey(OriginCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_origins_mappings'
        verbose_name = 'Origin mapping'


class OriginDetail(SourceMappingBase):
    mapping = models.ForeignKey(OriginMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_origin_details'
        verbose_name = 'Origin detail'
