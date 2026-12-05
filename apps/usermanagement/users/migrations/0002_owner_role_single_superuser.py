# Owner role and a single superuser (the site owner).
#
# 1. The 'Merchant Owner' group becomes 'Owner' (members and permissions kept), and stored
#    role lists (Announcement.target_roles, PowerBIReport.allowed_roles) are renamed too.
# 2. is_staff follows is_superuser: only the superuser reaches the Django admin.
# 3. A partial unique index allows at most one superuser. If more than one exists the
#    migration stops: demote the extra accounts first (see README, Access control).


from django.db import migrations, models

OLD, NEW = 'Merchant Owner', 'Owner'


def _rename_in_list(value):
    roles = [r.strip() for r in (value or '').split(',') if r.strip()]
    renamed = [NEW if r.lower() == OLD.lower() else r for r in roles]
    return ','.join(dict.fromkeys(renamed))


def forwards(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('usercore', 'User')

    old = Group.objects.filter(name=OLD).first()
    new = Group.objects.filter(name=NEW).first()
    if old and new:
        new.permissions.add(*old.permissions.all())
        for user in User.objects.filter(groups=old):
            user.groups.add(new)
        old.delete()
    elif old:
        old.name = NEW
        old.save(update_fields=['name'])
    else:
        Group.objects.get_or_create(name=NEW)

    for app_label, model_name, field in [
        ('notificationsannouncements', 'Announcement', 'target_roles'),
        ('powerbiembedded', 'PowerBIReport', 'allowed_roles'),
    ]:
        Model = apps.get_model(app_label, model_name)
        for obj in Model.objects.filter(**{f'{field}__icontains': OLD}):
            setattr(obj, field, _rename_in_list(getattr(obj, field)))
            obj.save(update_fields=[field])

    User.objects.exclude(is_staff=models.F('is_superuser')).update(is_staff=models.F('is_superuser'))

    superusers = list(User.objects.filter(is_superuser=True).values_list('email', flat=True))
    if len(superusers) > 1:
        raise RuntimeError(
            'Only one superuser (the site owner) is allowed, found: ' + ', '.join(superusers)
            + '. Demote the others (is_superuser=False) and run migrate again.'
        )


def backwards(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Group.objects.filter(name=NEW).update(name=OLD)


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("usercore", "0001_initial"),
        ("notificationsannouncements", "0002_initial"),
        ("powerbiembedded", "0002_initial"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_superuser", True)),
                fields=("is_superuser",),
                name="users_single_superuser",
            ),
        ),
    ]
