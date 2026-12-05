from django.contrib.auth.models import Group, Permission

# Roles are Django groups and always apply to the user's assigned properties only.
# Owner and Admin are peers (full rights, including user management, on their own
# properties). Platform-wide rights belong to the single superuser (the site owner),
# which is not a role and can never be assigned from the portal or the API.
ROLE_OWNER = 'Owner'
ROLE_ADMIN = 'Admin'
ROLE_MANAGER = 'Manager'
ROLE_OPERATOR = 'Operator'
ROLE_VIEWER = 'Viewer'

# Highest first: the order used in forms and filters.
ROLE_NAMES = [ROLE_OWNER, ROLE_ADMIN, ROLE_MANAGER, ROLE_OPERATOR, ROLE_VIEWER]
# Roles that may create and manage users on their own properties.
PROPERTY_ADMIN_ROLES = [ROLE_OWNER, ROLE_ADMIN]

# Shown as the role of the superuser; not a group and never assignable.
SITE_OWNER_LABEL = 'Site owner'

ROLE_PRIORITY = {
    ROLE_VIEWER: 1,
    ROLE_OPERATOR: 2,
    ROLE_MANAGER: 3,
    ROLE_ADMIN: 4,
    ROLE_OWNER: 5,
}


def get_highest_role(user) -> str:
    if not getattr(user, 'is_authenticated', False):
        return ''
    if user.is_superuser:
        return SITE_OWNER_LABEL
    group_names = list(user.groups.values_list('name', flat=True))
    if not group_names:
        return ROLE_VIEWER
    return max(group_names, key=lambda name: ROLE_PRIORITY.get(name, 0))


def _grant_app_permissions(group: Group, app_labels: list[str], actions: list[str]):
    permissions = Permission.objects.none()
    for action in actions:
        permissions = permissions | Permission.objects.filter(content_type__app_label__in=app_labels, codename__startswith=f'{action}_')
    group.permissions.add(*permissions.distinct())


def _grant_explicit_permissions(group: Group, permission_codes: list[str]):
    for permission_code in permission_codes:
        app_label, codename = permission_code.split('.', 1)
        permission = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
        if permission:
            group.permissions.add(permission)


def seed_default_groups():
    groups = {role: Group.objects.get_or_create(name=role)[0] for role in ROLE_NAMES}

    for group in groups.values():
        group.permissions.clear()

    # Owner and Admin hold every model permission, but the portal still limits them to
    # their assigned properties (apps.core.common.access); the Django admin is superuser-only.
    for role in PROPERTY_ADMIN_ROLES:
        groups[role].permissions.set(Permission.objects.all())

    manager = groups[ROLE_MANAGER]
    _grant_app_permissions(manager, ['analyticskpi', 'notificationsinbox', 'powerbiembedded', 'dataopsfiles'], ['view'])
    _grant_app_permissions(manager, ['settingsmappings'], ['view', 'add', 'change'])
    _grant_explicit_permissions(
        manager,
        [
            'propertycore.view_dashboard',
            'propertycore.view_reports',
            'propertycore.view_dataops',
            'propertycore.manage_mappings',
            'profilecore.view_profile',
            'profilecore.change_profile',
            'dataopsfiles.download_filerecord',
        ],
    )

    operator = groups[ROLE_OPERATOR]
    _grant_app_permissions(operator, ['analyticskpi', 'notificationsinbox', 'powerbiembedded', 'dataopsfiles', 'settingsmappings'], ['view'])
    _grant_explicit_permissions(operator, ['propertycore.view_dashboard', 'propertycore.view_reports', 'propertycore.view_dataops'])

    viewer = groups[ROLE_VIEWER]
    _grant_app_permissions(viewer, ['analyticskpi', 'notificationsinbox', 'powerbiembedded', 'dataopsfiles', 'settingsmappings'], ['view'])
    _grant_explicit_permissions(viewer, ['propertycore.view_dashboard', 'propertycore.view_reports', 'propertycore.view_dataops'])

    return groups
