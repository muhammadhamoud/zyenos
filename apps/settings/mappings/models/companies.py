from django.db import models

from apps.settings.mappings.models.base import MappingCategoryBase, MappingGroupBase, SourceMappingBase, StandardCodeBase


class CompanyGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_companies_groups'
        verbose_name = 'Company group'


class CompanyCategory(MappingCategoryBase):
    group = models.ForeignKey(CompanyGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingCategoryBase.Meta):
        db_table = 'settings_companies_categories'
        verbose_name = 'Company category'
        verbose_name_plural = 'Company categories'


class CompanyMapping(StandardCodeBase):
    category = models.ForeignKey(CompanyCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_companies_mappings'
        verbose_name = 'Company mapping'


class CompanyDetail(SourceMappingBase):
    mapping = models.ForeignKey(CompanyMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_company_details'
        verbose_name = 'Company detail'
