from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class GuestCountryGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_guest_countries_groups'
        verbose_name = 'Guest Country group'


class GuestCountryCategory(MappingCategoryBase):
    group = models.ForeignKey(GuestCountryGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_guest_countries_categories'
        verbose_name = 'Guest Country category'
        verbose_name_plural = 'Guest Country categories'


class GuestCountryMapping(StandardCodeBase):
    category = models.ForeignKey(GuestCountryCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_guest_countries_mappings'
        verbose_name = 'Guest Country mapping'


class GuestCountryDetail(SourceMappingBase):
    mapping = models.ForeignKey(GuestCountryMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_guest_country_details'
        verbose_name = 'Guest Country detail'
