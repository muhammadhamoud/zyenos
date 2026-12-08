"""
Which pages the Angular app already has. ANGULAR_ROUTES maps a Django URL name to its Angular route (with the same
URL arguments, e.g. {slug}). Every link the API sends goes through link() or link_for_url(): it becomes an Angular
`route` when the page is ported, else keeps its Django `href` and opens the Django page. As sections are ported, add
their URL names here and the menus, tiles and links switch over by themselves.

The Angular routes mirror the Django paths without the trailing slash (the app is served at the site root), so
/exchange/12 is the app's page and /exchange/12/ the Django one.
"""

from django.urls import NoReverseMatch, Resolver404, resolve, reverse

ANGULAR_ROUTES = {
    'analytics:metrics': '/dashboard',
    'powerbi:group-list': '/reports',
    'powerbi:group-detail': '/reports/groups/{slug}',
    'powerbi:report-detail': '/reports/reports/{slug}',
    'notifications:list': '/notifications',
    'announcements:list': '/announcements',
    'help:home': '/help',
    'help:articles': '/help/articles',
    'help:article': '/help/articles/{slug}',
    'help:tickets': '/help/tickets',
    'help:ticket-new': '/help/tickets/new',
    'help:ticket': '/help/tickets/{pk}',
    'help:chat': '/help/chat',
    'dataops:dashboard': '/dataops',
    'dataops:day': '/dataops/days/{pk}/{date}',
    'dataops:requests': '/dataops/requests',
    'exchange:home': '/exchange',
    'exchange:table': '/exchange/{pk}',
    'exchange:currencies': '/exchange/currencies',
    'properties:profile-list': '/properties',
    'properties:portfolio-list': '/portfolios',
    'properties:portfolio-create': '/portfolios/new',
    'properties:portfolio-update': '/portfolios/{pk}',
    'properties:organization-list': '/organizations',
    'properties:organization-detail': '/organizations/{pk}',
    'properties:organization-create': '/organizations/new',
    'properties:organization-update': '/organizations/{pk}/edit',
    'properties:cluster-create': '/clusters/new',
    'properties:cluster-update': '/clusters/{pk}/edit',
    'properties:profile-update': '/properties/{pk}',
    'properties:property-update': '/properties/{pk}',
    'properties:property-create': '/properties/new',
    'properties:property-setup': '/properties/setup',
    'properties:property-import': '/properties/import',   # Angular only (no Django page)
    'properties:attribute-list': '/attributes',
    'properties:attribute-create': '/attributes/new',
    'properties:attribute-update': '/attributes/{pk}',
    'properties:attribute-delete': '/attributes/{pk}',
    'profiles:detail': '/profile',
    'profiles:update': '/profile',
    'profiles:change-password': '/profile',
    'users:list': '/users',
    'settings_mappings:overview': '/mappings',
    'settings_mappings:audit': '/mappings/audit',
    'settings_mappings:group-list': '/mappings/{domain}/group',
    'settings_mappings:category-list': '/mappings/{domain}/category',
    'settings_mappings:domain-list': '/mappings/{domain}/mapping',
    'settings_mappings:detail-list': '/mappings/{domain}/detail',
    'settings_mappings:group-create': '/mappings/{domain}/group/new',
    'settings_mappings:group-update': '/mappings/{domain}/group/{pk}/edit',
    'settings_mappings:group-delete': '/mappings/{domain}/group/{pk}/edit',
    'settings_mappings:category-create': '/mappings/{domain}/category/new',
    'settings_mappings:category-update': '/mappings/{domain}/category/{pk}/edit',
    'settings_mappings:category-delete': '/mappings/{domain}/category/{pk}/edit',
    'settings_mappings:domain-create': '/mappings/{domain}/mapping/new',
    'settings_mappings:domain-update': '/mappings/{domain}/mapping/{pk}/edit',
    'settings_mappings:domain-delete': '/mappings/{domain}/mapping/{pk}/edit',
    'settings_mappings:domain-detail': '/mappings/{domain}/mapping/{pk}',
    'settings_mappings:detail-create': '/mappings/{domain}/detail/new',
    'settings_mappings:detail-update': '/mappings/{domain}/detail/{pk}/edit',
    'settings_mappings:detail-detail': '/mappings/{domain}/detail/{pk}',
    'settings_mappings:domain-hierarchy': '/mappings/{domain}/hierarchy',
    'settings_mappings:domain-hierarchy-tree': '/mappings/{domain}/hierarchy',
    'settings_mappings:calendar': '/mappings/calendar',
    'settings_mappings:standard': '/mappings/standard',
    'settings_mappings:mapping_bulk_copy': '/mappings/copy',
    'budget:home': '/planning/budget',
    'budget:version': '/planning/budget/versions/{pk}',
    'budget:editor': '/planning/budget/versions/{pk}/edit',
    'forecast:home': '/planning/forecast',
    'forecast:version': '/planning/forecast/versions/{pk}',
    'forecast:editor': '/planning/forecast/versions/{pk}/edit',
    'forecast:system': '/planning/forecast/system',
    'actual:home': '/planning/actual',
    'actual:version': '/planning/actual/versions/{pk}',
    'actual:editor': '/planning/actual/versions/{pk}/edit',
    'users:create': '/users/new',
    'users:detail': '/users/{pk}',
    'users:update': '/users/{pk}/edit',
    # Sign-in and account pages (open without a session; apps/api/app/auth.py, spa.PUBLIC). The reset e-mail's link
    # still names the Django URL, which sends on to the Angular page.
    'login': '/login',
    'password_reset': '/password-reset',
    'password_reset_done': '/password-reset/sent',
    'password_reset_confirm': '/reset/{uidb64}/{token}',
    'password_reset_complete': '/reset/complete',
}


def link(url_name: str, **kwargs) -> dict:
    """{'route': '/reports/groups/x', 'href': None} for a ported page, else {'route': None, 'href': '/django/url/'}
    (both None when the URL name doesn't resolve)."""
    if url_name in ANGULAR_ROUTES:
        try:
            return {'route': ANGULAR_ROUTES[url_name].format(**kwargs), 'href': None}
        except (KeyError, IndexError):
            pass
    try:
        return {'route': None, 'href': reverse(url_name, kwargs=kwargs or None)}
    except NoReverseMatch:
        return {'route': None, 'href': None}


def link_for_url(href: str | None) -> dict:
    """The same for a Django URL already built (e.g. a model's get_absolute_url): its route if that page is ported."""
    if not href:
        return {'route': None, 'href': None}
    path, _, query = href.partition('?')
    if path.startswith('/app/'):   # the app's old address (links saved before it moved to the root)
        return {'route': href[4:], 'href': None}
    try:
        match = resolve(path)
    except Resolver404:
        return {'route': None, 'href': href}
    if match.url_name == 'spa-path':   # no Django page: a page of the app itself (e.g. /finance/contracts/3)
        return {'route': href, 'href': None}
    target = link(match.view_name, **match.kwargs)
    if target['route']:
        return {'route': target['route'] + (f'?{query}' if query else ''), 'href': None}
    return {'route': None, 'href': href}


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
            target = {'route': item['app_route'], 'href': None} if item.get('app_route') else link(item['url_name'])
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
