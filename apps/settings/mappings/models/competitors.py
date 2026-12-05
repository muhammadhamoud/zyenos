from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class CompetitorGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_competitors_groups'
        verbose_name = 'Competitor group'


class CompetitorCategory(MappingCategoryBase):
    group = models.ForeignKey(CompetitorGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_competitors_categories'
        verbose_name = 'Competitor category'
        verbose_name_plural = 'Competitor categories'


class CompetitorMapping(StandardCodeBase):
    category = models.ForeignKey(CompetitorCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_competitors_mappings'
        verbose_name = 'Competitor mapping'


class CompetitorDetail(SourceMappingBase):
    mapping = models.ForeignKey(CompetitorMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_competitor_details'
        verbose_name = 'Competitor detail'
