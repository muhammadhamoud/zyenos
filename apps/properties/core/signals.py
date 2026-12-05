"""Every new organization starts with the standard property attributes (see attributes.STANDARD_ATTRIBUTES)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.properties.core.models import Organization


@receiver(post_save, sender=Organization, dispatch_uid='organization_standard_attributes')
def organization_standard_attributes(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        from apps.properties.core.attributes import ensure_standard_attributes
        ensure_standard_attributes(instance)
