import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction

from apps.core.common.access import get_user_property_ids
from apps.usermanagement.users.models import UserClusterAccess, UserOrganizationAccess, UserPropertyAccess

User = get_user_model()


def sync_user_role(user: User, role_name: str | None):
    """Give the user exactly one role group (or none)."""
    if not role_name:
        user.groups.clear()
        return user
    group = Group.objects.filter(name=role_name).first()
    if group is None:
        # the role groups were never seeded on this portal (setup_portal / seed_roles): create them now, with their
        # permissions, instead of silently keeping the old role
        from apps.usermanagement.roles.services import ROLE_NAMES, seed_default_groups
        if role_name not in ROLE_NAMES:
            raise ValueError(f'Unknown role: {role_name}')
        seed_default_groups()
        group = Group.objects.get(name=role_name)
    user.groups.set([group])
    return user


@transaction.atomic
def sync_user_properties(user: User, properties, assigned_by=None):
    """
    Make the user's assignments match `properties`, but only within the properties the
    acting user controls: assignments to properties outside the actor's scope are kept.
    """
    wanted_ids = {prop.id for prop in properties}
    actor_scope = set(get_user_property_ids(assigned_by)) if assigned_by else None

    removable = user.property_assignments.exclude(property_id__in=wanted_ids)
    if actor_scope is not None:
        removable = removable.filter(property_id__in=actor_scope)
    removable.delete()

    existing_ids = set(user.property_assignments.values_list('property_id', flat=True))
    UserPropertyAccess.objects.bulk_create(
        [
            UserPropertyAccess(user=user, property_id=prop_id, assigned_by=assigned_by)
            for prop_id in wanted_ids - existing_ids
        ]
    )

    if not user.property_assignments.filter(is_primary=True).exists():
        first = user.property_assignments.order_by('created_at').first()
        if first:
            first.is_primary = True
            first.save(update_fields=['is_primary'])
    return user


def _sync_grants(user, related, model, field, wanted, allowed_ids, assigned_by):
    """Make user's `model` grants match `wanted`, touching only grants the actor may manage (`allowed_ids`)."""
    wanted_ids = {obj.id for obj in wanted}
    current = getattr(user, related)
    removable = current.exclude(**{f'{field}_id__in': wanted_ids})
    if allowed_ids is not None:
        removable = removable.filter(**{f'{field}_id__in': allowed_ids})
    removable.delete()
    existing = set(current.values_list(f'{field}_id', flat=True))
    model.objects.bulk_create([model(user=user, assigned_by=assigned_by, **{f'{field}_id': i}) for i in wanted_ids - existing])


@transaction.atomic
def sync_user_organizations(user, organizations, assigned_by=None, allowed=None):
    allowed_ids = None if allowed is None else list(allowed.values_list('id', flat=True))
    _sync_grants(user, 'organization_assignments', UserOrganizationAccess, 'organization', organizations, allowed_ids, assigned_by)


@transaction.atomic
def sync_user_clusters(user, clusters, assigned_by=None, allowed=None):
    allowed_ids = None if allowed is None else list(allowed.values_list('id', flat=True))
    _sync_grants(user, 'cluster_assignments', UserClusterAccess, 'cluster', clusters, allowed_ids, assigned_by)


def suggest_username(email: str, exclude_pk=None) -> str:
    """
    A free username from an e-mail address: 'muhammad.hamoud@gmail.com' -> 'muhammad.hamoud',
    or 'muhammad.hamoud1', 'muhammad.hamoud2', ... when taken. Usernames are stored lower-case.
    """
    local = (email or '').split('@', 1)[0].strip().lower()
    base = re.sub(r'[^a-z0-9._+-]', '', local).strip('.-_+')[:140] or 'user'
    taken_qs = User.objects.filter(username__iregex=r'^' + re.escape(base) + r'[0-9]*$')
    if exclude_pk:
        taken_qs = taken_qs.exclude(pk=exclude_pk)
    taken = {name.lower() for name in taken_qs.values_list('username', flat=True)}
    if base not in taken:
        return base
    n = 1
    while f'{base}{n}' in taken:
        n += 1
    return f'{base}{n}'


def send_welcome_again(user, request, actor) -> tuple[str, str]:
    """Site owner sends the welcome e-mail again. ('success' | 'warning' | 'error', message): used by the Django page
    and the Angular API. The user's current password keeps working until they choose a new one."""
    from apps.usermanagement.users.emails import send_welcome_email
    if not user.is_active:
        return 'warning', f'{user.email} is inactive: activate the user first, then send the welcome e-mail.'
    if send_welcome_email(user, request, invited_by=actor):
        return 'success', f'Welcome e-mail sent again to {user.email}.'
    return 'error', f'The welcome e-mail to {user.email} could not be sent. Check the e-mail settings (EMAIL_* in .env).'


def toggle_active(user) -> bool:
    """Activate or deactivate a managed user; returns the new state."""
    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])
    return user.is_active
