from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.settings.mappings.models.base import SourceMappingBase
from apps.settings.mappings.models.origins import OriginDetail
from apps.settings.mappings.models.segmentations import SegmentDetail


class RateCodeDetail(SourceMappingBase):
    """
    Opera rate code. It has no hierarchy of its own: it points at its market segment
    (SegmentDetail, from rate_header.market_code) and booking source (OriginDetail, shown as
    Booking Source, from rate_header.source_code) and inherits their standard codes.
    """

    mapping = models.ForeignKey(
        SegmentDetail, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='rate_code_details', verbose_name='market segment',
    )
    origin = models.ForeignKey(
        OriginDetail, on_delete=models.SET_NULL, null=True, blank=True, related_name='rate_code_details',
        verbose_name='booking source', help_text='The PMS origin of booking (source code) of this rate code.',
    )
    # Commission: code and flag come from the PMS (rate_header.commission_code / commission_yn, filled by the code
    # sync only while empty, so a user's change stays); the percentage is entered by the user (the PMS extract does
    # not send it yet).
    commission_code = models.CharField('Commission code', max_length=20, blank=True)
    commissionable = models.CharField('Commissionable', max_length=1, blank=True,
                                      choices=[('Y', 'Yes'), ('N', 'No')])
    commission_percent = models.DecimalField(
        'Commission %', max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Commission paid on this rate, in percent of the room revenue.')

    class Meta(SourceMappingBase.Meta):
        db_table = 'settings_rate_code_details'
        verbose_name = 'Rate Code detail'
