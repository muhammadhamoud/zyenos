from django.conf import settings


def _can_create_properties(user):
    from apps.properties.core.forms import can_create_properties  # forms import models; keep startup light
    return can_create_properties(user)

from apps.core.common.header_navigation import build_header_menu
from apps.core.common.sidebar_navigation import build_sidebar_menu

from apps.core.common.access import (
    actor_highest_role,
    can_manage_mappings,
    can_manage_users,
    can_view_dataops,
    can_view_mappings,
    can_view_reports,
    get_accessible_properties,
    get_current_property,
)


def _asset_version() -> str:
    """Changes whenever any of our own stylesheets or scripts changes (newest file time in static/css and static/js
    of the project), so browsers never keep a stale copy in dev, which has no hashed names. Production uses the
    hashed names from collectstatic instead."""
    import os
    stamp = 0
    for root in settings.STATICFILES_DIRS:
        for sub in ('css', 'js'):
            folder = os.path.join(root, sub)
            if not os.path.isdir(folder):
                continue
            for entry in os.scandir(folder):
                if entry.is_file():
                    stamp = max(stamp, int(entry.stat().st_mtime))
    return str(stamp)


def global_ui(request):
    from apps.core.siteinfo.services import get_site_info
    site = get_site_info()   # Django admin > Site information, with defaults
    context = {
        'ASSET_VERSION': _asset_version() if settings.DEBUG else '',
        'SITE': site,
        "APP_NAME": site.site_name,
        "APP_SLOGAN": site.slogan,
        "APP_LOGO": getattr(settings, "APP_LOGO", "img/logo.svg"),
        'DEBUG': settings.DEBUG,
        'TAILWIND_USE_CDN': settings.TAILWIND_USE_CDN,
        'available_properties': [],
        'available_properties_count': 0,
        'available_properties_first': None,
        'current_property': None,
        'property_scope': None,
        'available_portfolios': [],
        'latest_notifications': [],
        'unread_notifications_count': 0,
        'active_announcements_count': 0,
        'accessible_report_groups': [],
        'highest_role': '',
        'theme_preference': 'system',
        'can_manage_users': False,
        'can_manage_mappings': False,
        'can_view_mappings': False,
        'can_view_reports': False,
        'can_view_dataops': False,
        'dataops_open_count': 0,
        'dataops_open_latest': [],
        'dataops_attention': None,
    }
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return context

    available_properties = get_accessible_properties(request.user)
    current_property = get_current_property(request, request.user, available_properties)

    from apps.notifications.inbox.models import Notification
    from apps.properties.core.scope import get_scope
    from apps.notifications.announcements.models import Announcement
    from apps.powerbi.embedded.selectors import get_accessible_report_groups, scope_property_ids

    notifications = Notification.objects.filter(recipient=request.user)
    latest_notifications = notifications.order_by('-created_at')[:5]
    accessible_report_groups = getattr(request, '_accessible_report_groups', None)
    if accessible_report_groups is None:
        accessible_report_groups = list(get_accessible_report_groups(request.user, property_ids=scope_property_ids(request)))
        request._accessible_report_groups = accessible_report_groups
    active_announcements_count = (
        Announcement.objects.visible_to(request.user)
        .exclude(acknowledgements__user=request.user, acknowledgements__dismissed_at__isnull=False)
        .count()
    )
    profile = getattr(request.user, 'profile', None)
    dataops_open = None
    if can_view_dataops(request.user):
        from apps.dataops.files.inbox import visible_requests
        from apps.dataops.files.models import ReloadRequest
        dataops_open = visible_requests(request.user).filter(status=ReloadRequest.Status.OPEN).order_by('-created_at')

    # Counted once in the database: the header asks "how many?" several times, and len() on the queryset
    # loaded every property (1,000+ for the site team, ~250 ms per page).
    available_count = available_properties.count()
    context.update(
        {
            'available_properties': available_properties,
            'available_properties_count': available_count,
            'available_properties_first': available_properties.first() if available_count == 1 else None,
            **(switcher := switcher_choices(available_properties, current_property)),
            'current_property': current_property,
            'property_scope': (scope := get_scope(request)),
            **(portfolios := switcher_portfolios(request.user, scope, switcher['switcher_client_filter'])),
            # many portfolios: search on the server for everything (properties, clusters, portfolios)
            **({'switcher_client_filter': False} if portfolios['switcher_portfolios_total'] > SWITCHER_PORTFOLIOS + 10 else {}),
            **(switcher_clusters(request.user, scope, switcher['switcher_client_filter'])
               if available_count > 1 else {}),
            'latest_notifications': latest_notifications,
            'unread_notifications_count': notifications.filter(read_at__isnull=True).count(),
            'active_announcements_count': active_announcements_count,
            'accessible_report_groups': accessible_report_groups[:6],
            'highest_role': actor_highest_role(request.user),
            'theme_preference': getattr(profile, 'theme_preference', 'system') if profile else 'system',
            'can_manage_users': can_manage_users(request.user),
            'can_manage_mappings': can_manage_mappings(request.user),
            'can_create_properties': _can_create_properties(request.user),
            'can_view_mappings': can_view_mappings(request.user),
            'can_view_reports': can_view_reports(request.user),
            'can_view_dataops': can_view_dataops(request.user),
            'dataops_open_count': dataops_open.count() if dataops_open is not None else 0,
            'dataops_open_latest': list(dataops_open[:5]) if dataops_open is not None else [],
            'dataops_attention': _dataops_attention(request.user) if dataops_open is not None else None,
        }
    )
    return context



def app_navigation(request):
    if not request.user.is_authenticated:
        return {
            "sidebar_menu": [],
            "header_menu": [],
        }

    return {
        "sidebar_menu": build_sidebar_menu(request),
        "header_menu": build_header_menu(request),
    }


def _dataops_attention(user):
    from apps.dataops.files.monitor import attention_summary
    return attention_summary(user)


SWITCHER_LIMIT = 50   # properties rendered in the header switcher; more are found by typing (server search)


def switcher_choices(available_properties, current_property, limit=SWITCHER_LIMIT):
    """The switcher's property buttons: all of them for a short list (filtered in the browser), else the
    current property plus the first `limit` by name, and a server search for the rest."""
    # Read at most limit + 11 rows: loading every property (1,000+ for the site team) cost ~190 ms per page.
    from django.db.models import QuerySet
    is_qs = isinstance(available_properties, QuerySet)
    props = list(available_properties[:limit + 11]) if is_qs else list(available_properties)
    if len(props) <= limit + 10:
        return {'switcher_properties': props, 'switcher_more': 0, 'switcher_client_filter': True}
    total = available_properties.count() if is_qs else len(props)
    shown = props[:limit]
    if current_property and all(p.pk != current_property.pk for p in shown):
        shown = [current_property] + shown[:limit - 1]
    return {'switcher_properties': shown, 'switcher_more': total - len(shown), 'switcher_client_filter': False}


SWITCHER_CLUSTERS = 3   # clusters shown in the switcher before typing; the rest are found by search


def switcher_clusters(user, scope, client_filter, q='', limit=SWITCHER_CLUSTERS):
    """The switcher's cluster buttons: the current cluster first, then the first `limit`. For a short
    property list every cluster is rendered and the browser shows `limit` until the user types;
    otherwise the rest are found through properties:switch-options (`q`, up to 10 matches)."""
    from django.db.models import Q
    from apps.properties.core.scope import visible_clusters
    clusters = visible_clusters(user)
    if q:
        found = list(clusters.filter(Q(name__icontains=q) | Q(organization__name__icontains=q))[:10])
        return {'switcher_clusters': found, 'switcher_clusters_more': 0, 'switcher_cluster_limit': len(found),
                'switcher_clusters_orgs': len({c.organization_id for c in found})}
    clusters = list(clusters)
    current = getattr(scope, 'cluster', None) if scope else None
    if current:
        clusters = sorted(clusters, key=lambda c: c.pk != current.pk)   # stable: the rest keep their order
    shown = clusters if client_filter else clusters[:limit]
    return {'switcher_clusters': shown, 'switcher_clusters_more': max(len(clusters) - limit, 0),
            'switcher_cluster_limit': limit, 'switcher_clusters_orgs': len({c.organization_id for c in clusters})}


SWITCHER_PORTFOLIOS = 5   # portfolios shown in the switcher before typing; the rest are found by search


def switcher_portfolios(user, scope, client_filter, q='', limit=SWITCHER_PORTFOLIOS):
    """The switcher's portfolio buttons, like switcher_clusters: the current one first, then `limit`;
    all of them (filtered in the browser) when the list is short; `q` searches the name (up to 10)."""
    from apps.properties.core.scope import visible_portfolios
    portfolios = visible_portfolios(user)
    if q:
        found = list(portfolios.filter(name__icontains=q)[:10])
        return {'available_portfolios': found, 'switcher_portfolios_more': 0, 'switcher_portfolio_limit': len(found),
                'switcher_portfolios_total': len(found)}
    portfolios = list(portfolios)
    current = getattr(scope, 'portfolio', None) if scope else None
    if current:
        portfolios = sorted(portfolios, key=lambda p: p.pk != current.pk)
    client_filter = client_filter and len(portfolios) <= limit + 10
    return {'available_portfolios': portfolios if client_filter else portfolios[:limit],
            'switcher_portfolios_more': max(len(portfolios) - limit, 0), 'switcher_portfolio_limit': limit,
            'switcher_portfolios_total': len(portfolios)}
