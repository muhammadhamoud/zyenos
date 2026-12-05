from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class LoyaltyGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_loyalties_groups'
        verbose_name = 'Loyalty group'


class LoyaltyCategory(MappingCategoryBase):
    group = models.ForeignKey(LoyaltyGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_loyalties_categories'
        verbose_name = 'Loyalty category'
        verbose_name_plural = 'Loyalty categories'


class LoyaltyMapping(StandardCodeBase):
    category = models.ForeignKey(LoyaltyCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_loyalties_mappings'
        verbose_name = 'Loyalty mapping'


class LoyaltyDetail(SourceMappingBase):
    mapping = models.ForeignKey(LoyaltyMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_loyalty_details'
        verbose_name = 'Loyalty detail'
