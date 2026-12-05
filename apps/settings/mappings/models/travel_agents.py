from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class TravelAgentGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_travel_agents_groups'
        verbose_name = 'Travel Agent group'


class TravelAgentCategory(MappingCategoryBase):
    group = models.ForeignKey(TravelAgentGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_travel_agents_categories'
        verbose_name = 'Travel Agent category'
        verbose_name_plural = 'Travel Agent categories'


class TravelAgentMapping(StandardCodeBase):
    category = models.ForeignKey(TravelAgentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_travel_agents_mappings'
        verbose_name = 'Travel Agent mapping'


class TravelAgentDetail(SourceMappingBase):
    mapping = models.ForeignKey(TravelAgentMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_travel_agent_details'
        verbose_name = 'Travel Agent detail'
