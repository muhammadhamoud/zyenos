from django.db import models

from apps.settings.mappings.models.base import SourceMappingBase
from apps.settings.mappings.models.origins import OriginDetail
from apps.settings.mappings.models.segmentations import SegmentDetail


class RateCodeDetail(SourceMappingBase):
    """
    Opera rate code. It has no hierarchy of its own: it points at its market segment
    (SegmentDetail, from rate_header.market_code) and origin (OriginDetail, from
    rate_header.source_code) and inherits their standard codes.
    """

    mapping = models.ForeignKey(
        SegmentDetail, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='rate_code_details', verbose_name='market segment',
    )
    origin = models.ForeignKey(
        OriginDetail, on_delete=models.SET_NULL, null=True, blank=True, related_name='rate_code_details',
    )

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_rate_code_details'
        verbose_name = 'Rate Code detail'
