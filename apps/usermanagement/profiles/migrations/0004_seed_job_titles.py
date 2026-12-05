from django.db import migrations


def seed(apps, schema_editor):
    from apps.usermanagement.profiles.management.commands.seed_job_titles import seed_job_titles

    seed_job_titles(apps.get_model('profilecore', 'JobTitle'))


class Migration(migrations.Migration):
    dependencies = [('profilecore', '0003_job_titles')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
