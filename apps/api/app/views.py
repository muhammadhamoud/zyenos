"""
Endpoints of the Angular app (see __init__.py). Each one reuses the code behind the matching Django page, so both
frontends show the same figures and apply the same access rules.

    GET  /api/app/bootstrap/        everything the shell needs, once per visit: user, site, rights, menus, scope, counts
    GET  /api/app/scope/options/    scope picker choices (?q= searches long lists)
    POST /api/app/scope/            {"value": "property:12" | "cluster:3" | "portfolio:4" | "all"}: switch the working scope
    GET  /api/app/dashboard/        the Dashboard (?period=MTD|... or ?start_date=&end_date=, ?property=<id>)
    GET  /api/app/reports/                       report groups of the scope (?q= also searches reports)
    GET  /api/app/reports/groups/<slug>/         one group and its reports
    GET  /api/app/reports/reports/<slug>/embed/  one report and its Power BI embed token (audited)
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
def _can_view_billing(user) -> bool:
    """Owners / Admins with billing to see (the site team uses Finance instead)."""
    from apps.core.common.access import user_is_site_owner
    if user_is_site_owner(user):
        return False
    from apps.finance.access import can_view_billing
    return can_view_billing(user)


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
    """The cached Reports menu, each group and report with its Angular route (or Django href)."""
    from apps.powerbi.embedded.context_processors import report_menu
    out = []
    for g in report_menu(request)['report_menu']:
        out.append({**g, **navigation.link_for_url(g['url']),
                    'items': [{**r, **navigation.link_for_url(r['url'])} for r in g['items']]})
    return out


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


def user_json(user) -> dict:
    """The signed-in user as the shell shows it (bootstrap; again after the profile is saved)."""
    from apps.core.common import access
    profile = getattr(user, 'profile', None)
    avatar = getattr(profile, 'avatar', None) if profile else None
    initials = ((user.first_name or user.email or '?')[:1] + (user.last_name or '')[:1]).upper()
    return {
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
    }


# ---------------------------------------------------------------------------------------------- endpoints
class BootstrapView(AppAPIView):
    def get(self, request):
        from apps.core.common import access
        from apps.core.common.context_processors import _can_create_properties
        from apps.core.siteinfo.services import get_site_info

        user = request.user
        site = get_site_info()
        get_token(request)   # sets the csrftoken cookie the app sends back as X-CSRFToken
        return Response({
            'user': user_json(user),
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
                'view_usage': access.can_manage_users(user),   # usage report (apps/usage/services.can_view)
                'create_properties': _can_create_properties(user),
                'view_billing': _can_view_billing(user),   # customers' Billing page (apps/finance/access.py)
                'manage_finance': access.user_is_site_owner(user),   # Finance (site owner)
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
                'property_create': '/app' + navigation.link('properties:property-create')['route'],   # in-app route
                'dataops': reverse('dataops:dashboard'),
                'dataops_requests': reverse('dataops:requests'),
                'reports': reverse('powerbi:group-list'),
                'exchange': reverse('exchange:home'),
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
            target = navigation.link_for_url(a['href'])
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
            'mapping': ({**mapping, 'todo': [{'label': d['label'], 'unmapped': d['unmapped'], **navigation.link_for_url(d['url'])}
                                                for d in mapping.get('todo', [])]}
                        if ctx['show_mappings'] and mapping else None),
            'show_mappings': ctx['show_mappings'],
            'dataops': dataops,
            # {route, href}: a ported page opens inside the app (no reload of the shell), else its Django page
            'links': {key: navigation.link(name) for key, name in (
                ('mappings', 'settings_mappings:overview'),
                ('mapping_audit', 'settings_mappings:audit'),
                ('properties', 'properties:profile-list'),
                ('users', 'users:list'),
                ('announcements', 'announcements:list'),
                ('dataops', 'dataops:dashboard'),
                ('dataops_requests', 'dataops:requests'),
            )},
        })


# ---------------------------------------------------------------------------------------------- reports (Power BI)
def _group_json(g) -> dict:
    return {'slug': g.slug, 'name': g.name, 'description': getattr(g, 'description', '') or '',
            'category': g.category or '', 'icon': g.icon or '', 'color': (g.color or 'sky').strip(),
            'reports': getattr(g, 'visible_reports', None)}


def _report_json(r) -> dict:
    return {'slug': r.slug, 'name': r.name, 'description': r.description or '', 'thumbnail_url': r.thumbnail_url or None,
            'group': {'slug': r.report_group.slug, 'name': r.report_group.name, 'color': (r.report_group.color or 'sky').strip()}}


class ReportsAPIView(AppAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        from apps.core.common.access import can_view_reports
        from rest_framework.exceptions import PermissionDenied
        if not can_view_reports(request.user):
            raise PermissionDenied('You do not have permission to view reports.')


class ReportGroupsView(ReportsAPIView):
    """Like powerbi:group-list: the scope's groups; a search matches a group by its name or one of its reports."""

    def get(self, request):
        from django.db.models import Q
        from apps.powerbi.embedded.selectors import get_accessible_report_groups, get_accessible_reports, scope_property_ids
        ids = scope_property_ids(request)
        groups = get_accessible_report_groups(request.user, property_ids=ids)
        q = (request.GET.get('q') or '').strip()
        hits = []
        if q:
            hits = list(get_accessible_reports(request.user, property_ids=ids).filter(
                Q(name__icontains=q) | Q(description__icontains=q) | Q(report_group__name__icontains=q))[:30])
            groups = groups.filter(Q(name__icontains=q) | Q(id__in=[r.report_group_id for r in hits]))
        groups = list(groups)
        # Groups flagged 'ribbon' (report catalog) are buttons on the page's ribbon, not cards.
        ribbon = [g for g in get_accessible_report_groups(request.user, property_ids=ids) if 'ribbon' in (g.visibility_flags or '')]
        return Response({'q': q, 'groups': [_group_json(g) for g in groups if 'ribbon' not in (g.visibility_flags or '')],
                         'ribbon': [{'slug': g.slug, 'name': g.name, 'icon': g.icon or 'fa-folder'} for g in ribbon],
                         'reports': [_report_json(r) for r in hits]})


class ReportGroupView(ReportsAPIView):
    def get(self, request, slug):
        from apps.powerbi.embedded.selectors import get_accessible_report_groups, get_accessible_reports, scope_property_ids
        ids = scope_property_ids(request)
        group = get_accessible_report_groups(request.user, property_ids=ids).filter(slug=slug).first()
        if group is None:
            return Response({'detail': 'Report group not found.'}, status=status.HTTP_404_NOT_FOUND)
        reports = get_accessible_reports(request.user, group=group, property_ids=ids)
        return Response({'group': _group_json(group), 'reports': [_report_json(r) for r in reports]})


class ReportEmbedView(ReportsAPIView):
    """Like powerbi:report-detail: the embed token (short-lived, for this user's row-level security) and the
    report. Every request is written to the view audit, as on the Django page."""

    def get(self, request, slug):
        from apps.powerbi.embedded.views import accessible_report, embed_report
        report = accessible_report(request._request, slug)
        if report is None:
            return Response({'detail': 'Report not found.'}, status=status.HTTP_404_NOT_FOUND)
        config, error = embed_report(request._request, report)
        embed = None
        if config:
            embed = {'type': config.type, 'token_type': config.token_type, 'access_token': config.access_token,
                     'embed_url': config.embed_url, 'report_id': config.report_id, 'expires_at': config.expires_at}
        response = Response({'report': _report_json(report), 'embed': embed, 'error': error,
                             'classic_url': reverse('powerbi:report-detail', kwargs={'slug': report.slug})})
        response['Cache-Control'] = 'no-store'   # the token must not be kept by any cache
        return response
