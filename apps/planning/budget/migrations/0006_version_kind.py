from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    """A version is a budget or a (user) forecast; names and the active version are per kind."""

    dependencies = [
        ('planningbudget', '0005_approval_request'),
    ]

    operations = [
        migrations.AddField(
            model_name='budgetversion', name='kind',
            field=models.CharField(choices=[('budget', 'Budget'), ('forecast', 'Forecast')], db_index=True, default='budget', max_length=10),
        ),
        migrations.RemoveConstraint(model_name='budgetversion', name='budget_version_name_uniq'),
        migrations.RemoveConstraint(model_name='budgetversion', name='budget_version_one_active_per_target'),
        migrations.AddConstraint(
            model_name='budgetversion',
            constraint=models.UniqueConstraint(fields=('kind', 'organization', 'year', 'name'), name='budget_version_kind_name_uniq'),
        ),
        migrations.AddConstraint(
            model_name='budgetversion',
            constraint=models.UniqueConstraint(condition=Q(is_active=True), fields=('kind', 'organization', 'year', 'scope', 'cluster', 'single_property'),
                                               name='budget_version_kind_one_active_per_target', nulls_distinct=False),
        ),
    ]
