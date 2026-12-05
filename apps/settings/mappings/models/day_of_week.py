from django.db import models

from apps.settings.mappings.models.base import MappingGroupBase, SourceMappingBase


class DayOfWeekGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_day_of_week_groups'
        verbose_name = 'Day of Week group'


class DayOfWeekMapping(SourceMappingBase):
    group = models.ForeignKey(DayOfWeekGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_day_of_week_mappings'
        verbose_name = 'Day of Week mapping'
