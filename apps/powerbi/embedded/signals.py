"""Invalidate the cached Reports menu (menu_cache) when something that decides it changes."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from apps.powerbi.embedded import menu_cache
from apps.powerbi.embedded.models import (OrganizationReportGroupSubscription, PowerBIReport,
                                          PropertyReportGroupSubscription, PropertyReportSubscription, ReportGroup)

User = get_user_model()

for _model in (ReportGroup, PowerBIReport, PropertyReportGroupSubscription, OrganizationReportGroupSubscription,
               PropertyReportSubscription):
    post_save.connect(menu_cache.bump, sender=_model, dispatch_uid=f'report_menu_save_{_model.__name__}')
    post_delete.connect(menu_cache.bump, sender=_model, dispatch_uid=f'report_menu_delete_{_model.__name__}')

# Roles and permissions decide who may see reports and which (allowed_roles).
m2m_changed.connect(menu_cache.bump, sender=User.groups.through, dispatch_uid='report_menu_user_groups')
m2m_changed.connect(menu_cache.bump, sender=User.user_permissions.through, dispatch_uid='report_menu_user_perms')
m2m_changed.connect(menu_cache.bump, sender=Group.permissions.through, dispatch_uid='report_menu_group_perms')
post_save.connect(menu_cache.bump, sender=Group, dispatch_uid='report_menu_group_save')
post_delete.connect(menu_cache.bump, sender=Group, dispatch_uid='report_menu_group_delete')


@receiver(post_save, sender=User, dispatch_uid='report_menu_user_save')
def _user_saved(sender, instance, update_fields=None, **kwargs):
    # Signing in only stamps last_login: no reason to rebuild everyone's menu.
    if update_fields and set(update_fields) <= {'last_login'}:
        return
    menu_cache.bump()


def _property_created(sender, instance, created, raw=False, **kwargs):
    """A new property gets the report groups its organization subscribes to (subscriptions.py)."""
    if created and not raw:
        from apps.powerbi.embedded.subscriptions import subscribe_new_property
        subscribe_new_property(instance)
        from apps.finance.access import grant_new_property   # organization-wide plans of signed contracts
        grant_new_property(instance)
        from apps.finance.services import add_new_property   # the plans its organization's contracts list per property
        add_new_property(instance)


post_save.connect(_property_created, sender='propertycore.Property', dispatch_uid='report_subscribe_new_property')
