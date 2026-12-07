"""
Usage report of the Angular app (apps/usage): who uses the portal, which pages and reports, and sign-ins.

    GET  /api/app/usage/        the report (?days=7|30|90|365, ?user=<id> for one user). Owners / Admins only:
                                the site owner sees every user, an Owner / Admin the users they manage and themselves
    POST /api/app/usage/view/   {"path": "/reports"}: the page of the app the router just opened (any signed-in user)
"""

from __future__ import annotations

from django.db.models import Count
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.api.app.views import AppAPIView
from apps.usage import services
from apps.usage.models import PageView, SignIn


def _name(u) -> str:
    return getattr(u, 'display_name', '') or u.get_full_name() or u.email or u.get_username()


class UsageReportView(AppAPIView):
    def get(self, request):
        if not services.can_view(request.user):
            raise PermissionDenied('Only Owners and Admins can open the usage report.')
        try:
            days = int(request.GET.get('days') or 30)
        except ValueError:
            days = 30
        if days not in services.PERIODS:
            days = 30
        users = services.users_in_scope(request.user)
        one = None
        if request.GET.get('user'):
            one = users.filter(pk=request.GET['user']).first()
            if one is None:
                raise PermissionDenied('This user is not in your usage report.')

        since = services.since_for(days)
        scoped = users.filter(pk=one.pk) if one else users
        views = PageView.objects.filter(created_at__gte=since, user__in=scoped)
        signins = SignIn.objects.filter(created_at__gte=since, user__in=scoped)

        table = services.user_table(users, views, signins) if one is None else []
        return Response({
            'days': days,
            'periods': [{'days': d, 'label': label} for d, label in services.PERIODS.items()],
            'user': {'id': one.pk, 'name': _name(one), 'email': one.email} if one else None,
            'totals': {
                'views': views.count(),
                'active_users': views.values('user').distinct().count(),
                'users': scoped.count(),
                'signins': signins.filter(success=True).count(),
                'failed': signins.filter(success=False).count(),
            },
            'bucket': services.bucket_for(days),
            'series': [{'date': r['date'].isoformat(), 'views': r['views'], 'users': r['users'],
                        'signins': r['signins'], 'views_pct': r['views_pct']} for r in services.series(views, signins, days)],
            'areas': services.areas(views),
            'pages': services.top_pages(views),
            'reports': [{'name': r['report__name'], 'slug': r['report__slug'], 'opens': r['n'], 'failed': r['failed'],
                         'users': r['u'], 'last': r['last']}
                        for r in services.report_opens(scoped, since)],
            'people': [{'id': u.pk, 'name': _name(u), 'email': u.email, 'role': u.primary_role or 'User',
                        'views': u.n_views, 'signins': u.n_signins, 'failed': u.n_failed, 'last_seen': u.last_seen}
                       for u in table[:300]],
            'recent_signins': [{'at': s.created_at, 'name': _name(s.user) if s.user else s.username,
                                'user_id': s.user_id, 'success': s.success, 'ip': s.ip_address or '',
                                'browser': services.browser(s.user_agent)}
                               for s in signins.select_related('user').order_by('-created_at')[:25]],
        })


class UsageViewRecordView(AppAPIView):
    def post(self, request):
        services.record_app_view(request.user, str(request.data.get('path') or ''))
        return Response(status=204)
