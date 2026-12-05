from django.db import models

from apps.settings.mappings.models.base import MappingGroupBase, SourceMappingBase, StandardCodeBase


class SegmentGroup(MappingGroupBase):
    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_segment_groups'
        verbose_name = 'Segment group'


class SegmentCategory(MappingGroupBase):
    group = models.ForeignKey(SegmentGroup, on_delete=models.PROTECT, related_name='categories')

    class Meta(MappingGroupBase.Meta):
        db_table = 'settings_segment_categories'
        verbose_name = 'Segment category'
        verbose_name_plural = 'Segment categories'


class SegmentMapping(StandardCodeBase):
    category = models.ForeignKey(SegmentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='mappings')

    class Meta(StandardCodeBase.Meta):
        db_table = 'settings_segments'
        verbose_name = 'Segment mapping'


class SegmentDetail(SourceMappingBase):
    mapping = models.ForeignKey(SegmentMapping, on_delete=models.SET_NULL, null=True, blank=True, related_name='details')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_segment_details'
        verbose_name = 'Segment detail'
