"""
Read-side helpers for the mapping overview: coverage per domain and per property.

One grouped query per domain (property x counts), filtered to the properties in the user's
working scope. "Mapped" means the source code points at a standard code; for day-of-week,
which has no source level, it means the day belongs to a group.
"""

from django.db.models import Count, Max, Q

from apps.core.common.access import filter_queryset_for_user
from apps.settings.mappings.services.registry import DOMAINS

PRESENTATION_KEYS = (
    'card_border_class', 'card_ring_class', 'top_bar_class', 'progress_bar_class', 'icon_bg_class', 'icon_text_class',
    'title_hover_class', 'arrow_hover_class', 'button_class', 'button_hover_class', 'guide',
)


def _coverage_model(domain):
    """(model, relation field that means 'mapped') for a domain."""
    if domain.detail_model is not None:
        return domain.detail_model, 'mapping'
    return domain.mapping_model, 'group'


def mapping_overview_metrics(user, property_ids=None):
    domains, totals = [], {'mapped': 0, 'unmapped': 0, 'inactive': 0, 'review': 0}
    per_property: dict[int, dict] = {}

    for domain in DOMAINS:
        model, relation = _coverage_model(domain)
        if model is None:
            continue
        queryset = filter_queryset_for_user(model.objects.all(), user)
        if property_ids is not None:
            queryset = queryset.filter(property_id__in=property_ids)
        has_review = any(f.name == 'is_review_required' for f in model._meta.concrete_fields)
        has_synced = any(f.name == 'synced_at' for f in model._meta.concrete_fields)
        aggregates = {
            'total': Count('id'),
            'unmapped': Count('id', filter=Q(**{f'{relation}__isnull': True})),
            'inactive': Count('id', filter=Q(is_active=False)),
        }
        if has_review:
            aggregates['review'] = Count('id', filter=Q(is_review_required=True))
        if has_synced:
            aggregates['last_synced'] = Max('synced_at')
        rows = list(queryset.order_by().values('property_id').annotate(**aggregates))

        summary = {'total': 0, 'unmapped': 0, 'inactive': 0, 'review': 0, 'last_synced': None}
        for row in rows:
            for key in ('total', 'unmapped', 'inactive', 'review'):
                summary[key] += row.get(key, 0)
            if row.get('last_synced') and (summary['last_synced'] is None or row['last_synced'] > summary['last_synced']):
                summary['last_synced'] = row['last_synced']
            per_property.setdefault(row['property_id'], {})[domain.key] = {
                'total': row['total'], 'unmapped': row['unmapped'],
                'pct': round(100 * (row['total'] - row['unmapped']) / row['total']) if row['total'] else None,
            }
        summary['mapped'] = summary['total'] - summary['unmapped']
        summary['pct'] = round(100 * summary['mapped'] / summary['total']) if summary['total'] else None
        for key in totals:
            totals[key] += summary[key]

        config = domain.as_config()
        domains.append({
            'slug': domain.key, 'key': domain.key, 'label': domain.label, 'description': domain.description,
            'color': domain.color, 'icon': domain.icon, 'image': None,
            'syncable': domain.opera_source is not None,
            'source_label': domain.opera_source.label if domain.opera_source else 'Maintained manually',
            'list_url_name': 'settings_mappings:detail-list' if domain.detail_model else 'settings_mappings:domain-list',
            **{key: config[key] for key in PRESENTATION_KEYS},
            **summary,
        })

    return {
        'domains': domains,
        'total_domains': len(domains),
        'total_mapped': totals['mapped'],
        'total_unmapped': totals['unmapped'],
        'total_inactive': totals['inactive'],
        'total_review': totals['review'],
        'coverage_by_property': per_property,
    }
