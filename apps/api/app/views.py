"""
Endpoints of the Angular app (see __init__.py). Each one reuses the code behind the matching Django page, so both
frontends show the same figures and apply the same access rules.

    GET  /api/app/bootstrap/        everything the shell needs, once per visit: user, site, rights, menus, scope, counts
    GET  /api/app/scope/options/    scope picker choices (?q= searches long lists)
    POST /api/app/scope/            {"value": "property:12" | "cluster:3" | "portfolio:4" | "all"}: switch the working scope
    GET  /api/app/dashboard/        the Dashboard (?period=MTD|... or ?start_date=&end_date=, ?property=<id>)
"""

from __future__ import annotations

from django.conf import settings
from django.middleware.csrf import get_token
from django.templatetags.static import static
from django.urls import reverse
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.app import navigation


class AppAPIView(APIView):
    authentication_classes = [SessionAuthentication]   # same-domain app: Django session + CSRF
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]


# ---------------------------------------------------------------------------------------------- shared pieces
def _scope_data(request) -> dict:
    from apps.properties.core.scope import get_scope
    scope = get_scope(request)
    if scope is None:
        return {'kind': None, 'label': '', 'count': 0, 'value': None, 'property': None}
    value = {
        'property': lambda: f'property:{scope.properties[0].pk}' if scope.properties else None,
        'portfolio': lambda: f'portfolio:{scope.portfolio.pk}',
        'cluster': lambda: f'cluster:{scope.cluster.pk}',
        'all': lambda: 'all',
    }.get(scope.kind, lambda: None)()
    first = scope.properties[0] if scope.is_single and scope.properties else None
    return {
        'kind': scope.kind,
        'label': scope.label,
        'count': len(scope.properties),
        'value': value,
        'property': {'id': first.pk, 'name': first.name, 'resort': first.resort or ''} if first else None,
    }


def _report_menu(request) -> list:
    from apps.powerbi.embedded.context_processors import report_menu
    return report_menu(request)['report_menu']


def _counts(user) -> dict:
    from apps.core.common.access import can_view_dataops
    from apps.notifications.announcements.models import Announcement
    from apps.notifications.inbox.models import Notification
    out = {
        'notifications_unread': Notification.objects.filter(recipient=user, read_at__isnull=True).count(),
        'announcements': (Announcement.objects.visible_to(user)
                          .exclude(acknowledgements__user=user, acknowledgements__dismissed_at__isnull=False).count()),
        'dataops_open': 0,
        'help_open': 0,
    }
    try:
        from apps.helpcenter import services as help_services
        from apps.helpcenter.models import SupportTicket
        out['help_open'] = help_services.visible_tickets(user).filter(status__in=SupportTicket.ACTIVE).count()
    except Exception:   # help center not migrated yet: no badge
        pass
    if can_view_dataops(user):
        from apps.dataops.files.inbox import visible_requests
        from apps.dataops.files.models import ReloadRequest
        out['dataops_open'] = visible_requests(user).filter(status=ReloadRequest.Status.OPEN).count()
    return out


# ---------------------------------------------------------------------------------------------- endpoints
class BootstrapView(AppAPIView):
    def get(self, request):
        from apps.core.common import access
        from apps.core.common.context_processors import _can_create_properties
        from apps.core.siteinfo.services import get_site_info

        user = request.user
        site = get_site_info()
        profile = getattr(user, 'profile', None)
        avatar = getattr(profile, 'avatar', None) if profile else None
        get_token(request)   # sets the csrftoken cookie the app sends back as X-CSRFToken
        initials = ((user.first_name or user.email or '?')[:1] + (user.last_name or '')[:1]).upper()
        return Response({
            'user': {
                'id': user.pk,
                'email': user.email,
                'username': user.username or '',
                'name': getattr(user, 'display_name', '') or user.get_full_name() or '',
                'short_name': getattr(user, 'display_name', '') or user.first_name or '',
                'initials': initials,
                'role': user.primary_role or 'User',
                'avatar_url': avatar.url if avatar else None,
                'theme': getattr(profile, 'theme_preference', 'system') if profile else 'system',
                'is_site_owner': access.user_is_site_owner(user),
            },
            'site': {
                'name': site.site_name,
                'slogan': site.slogan,
                'logo_url': site.logo_url or None,
                'logo_dark_url': site.logo_dark_url or None,
                'logo_mark_url': static('img/logo-mark.svg'),
            },
            'can': {
                'manage_users': access.can_manage_users(user),
                'manage_mappings': access.can_manage_mappings(user),
                'view_mappings': access.can_view_mappings(user),
                'view_reports': access.can_view_reports(user),
                'view_dataops': access.can_view_dataops(user),
                'create_properties': _can_create_properties(user),
            },
            'sidebar': navigation.sidebar(user),
            'scope': _scope_data(request),
            'report_menu': _report_menu(request),
            'counts': _counts(user),
            'links': {
                'logout': reverse('logout'),
                'login': reverse('login'),
                'profile': reverse('profiles:detail'),
                'theme': reverse('profiles:theme'),
                'notifications': reverse('notifications:list'),
                'announcements': reverse('announcements:list'),
                'help': reverse('help:home'),
                'tickets': reverse('help:tickets'),
                'settings': reverse('settings_mappings:overview'),
                'users': reverse('users:list'),
                'property_profiles': reverse('properties:profile-list'),
                'portfolios': reverse('properties:portfolio-list'),
                'property_create': reverse('properties:property-create'),
                'dataops': reverse('dataops:dashboard'),
                'dataops_requests': reverse('dataops:requests'),
                'reports': reverse('powerbi:group-list'),
                'classic_dashboard': reverse('analytics:metrics'),
            },
            'debug': settings.DEBUG,
        })


class ScopeOptionsView(AppAPIView):
    def get(self, request):
        from apps.core.common.access import get_accessible_properties, get_current_property
        from apps.core.common.context_processors import switcher_choices, switcher_clusters, switcher_portfolios
        from apps.properties.core.scope import get_scope

        user, q = request.user, (request.GET.get('q') or '').strip()
        accessible = get_accessible_properties(user)
        scope = get_scope(request)
        if q:
            from django.db.models import Q
            props = list(accessible.filter(Q(name__icontains=q) | Q(resort__icontains=q) | Q(code__icontains=q))[:20])
            more = 0
        else:
            choice = switcher_choices(accessible, get_current_property(request, user, accessible), limit=20)
            props, more = choice['switcher_properties'], choice['switcher_more']
        clusters = switcher_clusters(user, scope, False, q=q, limit=5)['switcher_clusters']
        portfolios = switcher_portfolios(user, scope, False, q=q, limit=5)['available_portfolios']
        return Response({
            'total': accessible.count(),
            'more': more,
            'can_all': True,
            'properties': [{'value': f'property:{p.pk}', 'name': p.name, 'resort': p.resort or ''} for p in props],
            'clusters': [{'value': f'cluster:{c.pk}', 'name': c.name, 'organization': c.organization.name} for c in clusters],
            'portfolios': [{'value': f'portfolio:{p.pk}', 'name': p.name} for p in portfolios],
            'current': _scope_data(request)['value'],
        })


class ScopeView(AppAPIView):
    def post(self, request):
        from apps.properties.core.scope import set_scope
        scope = set_scope(request, str(request.data.get('value') or ''))
        if scope is None:
            return Response({'detail': 'Unable to switch scope.'}, status=status.HTTP_400_BAD_REQUEST)
        request.__dict__.pop('_report_menu', None)
        request.__dict__.pop('_accessible_report_groups', None)
        request.__dict__.pop('_accessible_reports', None)
        return Response({'scope': _scope_data(request), 'report_menu': _report_menu(request)})


class DashboardView(AppAPIView):
    """The Django Dashboard (apps.analytics.metrics.views.MetricsView) as data: same periods, figures and panels."""

    def get(self, request):
        from apps.analytics.metrics.views import PERIOD_LABELS, MetricsView
        from apps.core.common.access import can_view_dashboard, can_view_dataops

        if not can_view_dashboard(request.user):
            return Response({'detail': 'You do not have access to analytics.'}, status=status.HTTP_403_FORBIDDEN)
        page = MetricsView()
        page.setup(request._request)
        ctx = page.get_context_data()

        mapping = ctx.get('mapping')
        dataops = None
        if ctx['show_dataops'] and can_view_dataops(request.user):
            from apps.core.common.context_processors import _dataops_attention
            attention = _dataops_attention(request.user) or {}
            dataops = {
                'attention_properties': attention.get('properties', 0) if isinstance(attention, dict) else 0,
                'open_requests': _counts(request.user)['dataops_open'],
                'freshness': [{'resort': f['resort'], 'data_as_of': f['data_as_of'], 'behind': f['behind'], 'tone': f['tone']}
                              for f in ctx['freshness']],
                'freshness_more': ctx['freshness_more'],
                'freshness_behind': ctx['freshness_behind'],
            }
        apps = []
        for a in ctx['apps']:
            target = navigation.link(a['url_name']) if a.get('url_name') else {'route': None, 'href': a['href']}
            apps.append({'key': a['key'], 'label': a['label'], 'text': a['text'], 'icon': a['icon'], 'tone': a['tone'],
                         'kind': a['kind'], 'route': target['route'], 'href': target['href'] or a['href']})
        perf = ctx['perf']
        return Response({
            'scope_label': ctx['scope_label'],
            'scope_count': ctx['scope_count'],
            'period': ctx['period'],
            'period_label': ctx['period_label'],
            'periods': [{'key': p, 'title': PERIOD_LABELS[p]} for p in MetricsView.period_options],
            'is_custom_range': ctx['is_custom_range'],
            'start_date': ctx['start_date'],
            'end_date': ctx['end_date'],
            'data_as_of': ctx['data_as_of'],
            'data_as_of_latest': ctx['data_as_of_latest'],
            'is_site_owner': ctx['is_site_owner'],
            'perf': {'ready': perf.get('ready', False), 'error': bool(perf.get('error')), 'has_data': perf.get('has_data', False)},
            'cards': perf['cards'],
            'no_resort_count': len(ctx['no_resort']),
            'apps': apps,
            'mapping': ({**mapping, 'todo': [{'label': d['label'], 'unmapped': d['unmapped'], 'href': d['url']} for d in mapping.get('todo', [])]}
                        if ctx['show_mappings'] and mapping else None),
            'show_mappings': ctx['show_mappings'],
            'dataops': dataops,
            'links': {
                'mappings': reverse('settings_mappings:overview'),
                'mapping_audit': reverse('settings_mappings:audit'),
                'properties': reverse('properties:profile-list'),
                'users': reverse('users:list'),
                'announcements': reverse('announcements:list'),
                'dataops': reverse('dataops:dashboard'),
                'dataops_requests': reverse('dataops:requests'),
            },
        })
