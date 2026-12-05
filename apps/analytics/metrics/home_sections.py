"""
The sections under the Dashboard boxes: Apps, then Mappings & settings and Data management.

Apps are small tiles: the portal's own analysis pages, the user's Power BI report groups, and later
integrated applications. To add one, append an entry to APPS (url_name or an absolute url, an icon
from Font Awesome 5, a visibility check) — the Dashboard picks it up for everyone allowed to see it.
"""

from __future__ import annotations

import hashlib
import logging

from django.core.cache import cache
from django.urls import NoReverseMatch, reverse

from apps.core.common.access import can_manage_users, can_view_reports

log = logging.getLogger(__name__)

MAPPING_SECONDS = 300


def mapping_summary(user, property_ids: list[int]) -> dict | None:
    """Mapping coverage of the scope: percent mapped, codes to map/review, the domains needing most work.
    Cached five minutes per user and scope. None if it can't be computed."""
    from apps.settings.mappings.selectors.common import mapping_overview_metrics

    ids = sorted(property_ids)
    key = f'dashboard:mapping:{user.pk}:' + hashlib.md5(','.join(map(str, ids)).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        m = mapping_overview_metrics(user, ids)
    except Exception:  # noqa: BLE001 - the dashboard must render
        log.exception('dashboard mapping summary failed')
        return None
    total = m['total_mapped'] + m['total_unmapped']
    todo = []
    for d in sorted(m['domains'], key=lambda d: -d['unmapped']):
        if d['unmapped'] and len(todo) < 4:
            try:
                url = reverse(d['list_url_name'], kwargs={'domain': d['slug']}) + '?unmapped=on'
            except NoReverseMatch:
                url = reverse('settings_mappings:overview')
            todo.append({'label': d['label'], 'unmapped': d['unmapped'], 'pct': d['pct'], 'url': url})
    result = {
        'total': total,
        'unmapped': m['total_unmapped'],
        'review': m['total_review'],
        'pct': round(100 * m['total_mapped'] / total) if total else None,
        'domains': m['total_domains'],
        'todo': todo,
    }
    cache.set(key, result, MAPPING_SECONDS)
    return result


# --------------------------------------------------------------------------- apps

APPS = [
    {'key': 'executive', 'label': 'Executive overview', 'text': 'Headline KPIs across properties',
     'icon': 'fas fa-briefcase', 'tone': 'indigo', 'url_name': 'analytics:executive'},
    {'key': 'occupancy', 'label': 'Daily occupancy', 'text': 'Day-by-day rooms sold and occupancy',
     'icon': 'fas fa-bed', 'tone': 'cyan', 'url_name': 'analytics:occupancy'},
    {'key': 'revenue', 'label': 'Revenue', 'text': 'Room and total revenue trends',
     'icon': 'fas fa-coins', 'tone': 'emerald', 'url_name': 'analytics:revenue'},
    {'key': 'performance', 'label': 'Property performance', 'text': 'Compare properties side by side',
     'icon': 'fas fa-building', 'tone': 'blue', 'url_name': 'analytics:properties'},
    {'key': 'goals', 'label': 'Goals & scorecard', 'text': 'Targets and achievement',
     'icon': 'fas fa-bullseye', 'tone': 'rose', 'url_name': 'analytics:goals'},
    {'key': 'reports', 'label': 'Report library', 'text': 'All Power BI report groups',
     'icon': 'fas fa-file-alt', 'tone': 'violet', 'url_name': 'powerbi:group-list', 'visible_if': can_view_reports},
    {'key': 'users', 'label': 'Users', 'text': 'People, roles and property access',
     'icon': 'fas fa-users-cog', 'tone': 'slate', 'url_name': 'users:list', 'visible_if': can_manage_users},
]
MAX_REPORT_APPS = 4


def visible_apps(user, report_groups=()) -> list[dict]:
    """APPS the user may open, then their first Power BI report groups as report tiles."""
    tiles = []
    for app in APPS:
        check = app.get('visible_if')
        if check and not check(user):
            continue
        try:
            url = app.get('url') or reverse(app['url_name'])
        except NoReverseMatch:
            continue
        tiles.append({**app, 'href': url, 'kind': app.get('kind', 'page')})
    if can_view_reports(user):
        for group in list(report_groups)[:MAX_REPORT_APPS]:
            tiles.append({
                'key': f'report-{group.slug}', 'label': group.name, 'text': 'Power BI report',
                'icon': 'fas fa-chart-pie', 'tone': 'amber', 'kind': 'report',
                'href': reverse('powerbi:group-detail', kwargs={'slug': group.slug}),
            })
    return tiles
