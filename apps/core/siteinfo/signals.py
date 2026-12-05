from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.core.siteinfo.models import SiteInformation
from apps.core.siteinfo.services import clear_cache


@receiver(post_save, sender=SiteInformation)
@receiver(post_delete, sender=SiteInformation)
def _site_information_changed(**kwargs):
    clear_cache()
