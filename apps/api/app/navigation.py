"""
Which pages the Angular app already has. A menu item whose Django URL name is listed here becomes an Angular route
(`route`); every other item keeps its Django URL (`href`) and opens the Django page. As sections are ported, add
their URL names here: the menus switch over by themselves.
"""

from django.urls import NoReverseMatch, reverse

ANGULAR_ROUTES = {
    'analytics:metrics': '/dashboard',
}


def link(url_name: str, **kwargs) -> dict:
    """{'route': '/dashboard'} for a ported page, else {'href': '/settings/mappings/'} (None when it doesn't resolve)."""
    if url_name in ANGULAR_ROUTES and not kwargs:
        return {'route': ANGULAR_ROUTES[url_name], 'href': None}
    try:
        return {'route': None, 'href': reverse(url_name, kwargs=kwargs or None)}
    except NoReverseMatch:
        return {'route': None, 'href': None}


def sidebar(user) -> list[dict]:
    from apps.core.common.sidebar_navigation import SIDEBAR_MENU, is_visible
    out = []
    for section in SIDEBAR_MENU:
        if not is_visible(section.get('visible_if'), user):
            continue
        items = []
        for item in section.get('items', []):
            if not is_visible(item.get('visible_if'), user):
                continue
            target = link(item['url_name'])
            if not (target['route'] or target['href']):
                continue
            items.append({
                'label': item['label'],
                'icon': item.get('icon') or '',
                'icon_classes': item.get('icon_classes', 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'),
                **target,
            })
        if items:
            out.append({'title': section['title'], 'card': bool(section.get('card')), 'items': items})
    return out
