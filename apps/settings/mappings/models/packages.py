from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class PackageGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_packages_groups'
        verbose_name = 'Package group'


class PackageCategory(MappingCategoryBase):
    group = models.ForeignKey(PackageGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_packages_categories'
        verbose_name = 'Package category'
        verbose_name_plural = 'Package categories'


class PackageMapping(StandardCodeBase):
    category = models.ForeignKey(PackageCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_packages_mappings'
        verbose_name = 'Package mapping'


class PackageDetail(SourceMappingBase):
    mapping = models.ForeignKey(PackageMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_package_details'
        verbose_name = 'Package detail'
