"""Starter help content (apps/helpcenter/seed_content.py), once. Existing slugs are left as they are."""

from django.db import migrations


def seed(apps, schema_editor):
    from apps.helpcenter.seed_content import ARTICLES, CATEGORIES
    Category = apps.get_model('helpcenter', 'HelpCategory')
    Article = apps.get_model('helpcenter', 'HelpArticle')
    cats = {}
    for slug, name, desc, icon, color, order in CATEGORIES:
        cats[slug], _ = Category.objects.get_or_create(slug=slug, defaults={
            'name': name, 'description': desc, 'icon': icon, 'color': color, 'sort_order': order})
    have = set(Article.objects.values_list('slug', flat=True))
    Article.objects.bulk_create([
        Article(slug=slug, category=cats.get(cat), kind=kind, title=title, summary=summary, is_featured=featured,
                sort_order=order, tags=tags, body=body.strip(), is_published=True)
        for slug, cat, kind, title, summary, featured, order, tags, body in ARTICLES if slug not in have
    ])


class Migration(migrations.Migration):

    dependencies = [
        ('helpcenter', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
