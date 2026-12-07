"""Usage report figures (views.UsageReportView).

Who is in the report: the site owner sees every user; an Owner / Admin sees themselves and the users they manage
(apps.usermanagement.users.selectors.get_manageable_users); nobody else opens the report.
"""
from __future__ import annotations

from collections import Counter, OrderedDict
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, IntegerField, Max, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, TruncDate, TruncMonth, TruncWeek
from django.utils import timezone

from apps.core.common.access import can_manage_users, user_is_site_owner

from .models import PageView, SignIn

PERIODS = OrderedDict([(7, 'Last 7 days'), (30, 'Last 30 days'), (90, 'Last 90 days'), (365, 'Last 12 months')])

# Portal area of a page, from its view's namespace (resolver_match.view_name "namespace:name").
AREAS = {
    'analytics': 'Dashboard', 'powerbi': 'Reports', 'reports': 'Reports',
    'budget': 'Budget & forecast', 'forecast': 'Budget & forecast', 'planning': 'Budget & forecast',
    'dataops': 'Data management', 'exchange': 'Data management',
    'settings_mappings': 'Mappings & settings', 'siteinfo': 'Mappings & settings',
    'help': 'Help center', 'announcements': 'Announcements', 'notifications': 'Notifications', 'jobs': 'Notifications',
    'users': 'Administration', 'properties': 'Administration', 'profiles': 'My profile', 'usage': 'Usage report',
    'insights': 'AI insights',
}


# Angular pages (/app/<segment>/...): recorded with view_name "app:<segment>"; their area, by that first segment.
APP_AREAS = {
    'dashboard': 'Dashboard', 'reports': 'Reports', 'insights': 'AI insights',
    'planning': 'Budget & forecast', 'dataops': 'Data management', 'exchange': 'Data management',
    'mappings': 'Mappings & settings', 'help': 'Help center', 'announcements': 'Announcements',
    'notifications': 'Notifications', 'users': 'Administration', 'properties': 'Administration',
    'portfolios': 'Administration', 'organizations': 'Administration', 'clusters': 'Administration',
    'attributes': 'Administration', 'profile': 'My profile', 'usage': 'Usage report',
}


def record_app_view(user, path: str):
    """One page of the Angular app the user opened (path as the router shows it, e.g. /reports/groups/x)."""
    from django.conf import settings
    if not getattr(settings, 'USAGE_TRACKING', True) or not user.is_authenticated:
        return None
    path = '/' + (path or '').split('?')[0].split('#')[0].strip().strip('/')
    segment = path.strip('/').split('/')[0] or 'dashboard'
    return PageView.objects.create(user=user, path=('/app' + path)[:300], view_name=f'app:{segment}'[:120])


def can_view(user) -> bool:
    return can_manage_users(user)


def users_in_scope(actor):
    """The users this report covers for the actor (a queryset)."""
    User = get_user_model()
    if user_is_site_owner(actor):
        return User.objects.all()
    if not can_manage_users(actor):
        return User.objects.none()
    from apps.usermanagement.users.selectors import get_manageable_users
    ids = list(get_manageable_users(actor).values_list('pk', flat=True)) + [actor.pk]
    return User.objects.filter(pk__in=ids)


def area_of(view_name: str) -> str:
    ns, _, name = (view_name or '').partition(':')
    if ns == 'app':
        return APP_AREAS.get(name, name.capitalize() or 'Other')
    return AREAS.get(ns, ns.replace('_', ' ').capitalize() or 'Other')


def since_for(days: int) -> datetime:
    start = timezone.localdate() - timedelta(days=days - 1)
    return timezone.make_aware(datetime.combine(start, time.min))


def bucket_for(days: int) -> str:
    return 'day' if days <= 31 else 'week' if days <= 120 else 'month'


def series(views, signins, days: int) -> list[dict]:
    """Per day / week / month: page views, active users, sign-ins; every bucket present (zero when quiet)."""
    kind = bucket_for(days)
    trunc = {'day': TruncDate, 'week': TruncWeek, 'month': TruncMonth}[kind]
    tz = timezone.get_current_timezone()

    def key(v):
        return v.date() if isinstance(v, datetime) else v

    pv = {key(r['b']): r for r in views.annotate(b=trunc('created_at', tzinfo=tz)).values('b')
          .annotate(n=Count('id'), u=Count('user', distinct=True))}
    si = {key(r['b']): r['n'] for r in signins.filter(success=True).annotate(b=trunc('created_at', tzinfo=tz))
          .values('b').annotate(n=Count('id'))}

    start, end = timezone.localdate() - timedelta(days=days - 1), timezone.localdate()
    buckets, d = [], start
    if kind == 'week':
        d = start - timedelta(days=start.weekday())
    elif kind == 'month':
        d = start.replace(day=1)
    while d <= end:
        buckets.append(d)
        if kind == 'day':
            d += timedelta(days=1)
        elif kind == 'week':
            d += timedelta(days=7)
        else:
            d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)

    rows = [{'date': b, 'views': pv.get(b, {}).get('n', 0), 'users': pv.get(b, {}).get('u', 0), 'signins': si.get(b, 0)}
            for b in buckets]
    for metric in ('views', 'users', 'signins'):
        top = max((r[metric] for r in rows), default=0) or 1
        for r in rows:
            r[metric + '_pct'] = round(100 * r[metric] / top, 1)
    label = {'day': 'd M', 'week': 'd M', 'month': 'M Y'}[kind]
    for r in rows:
        r['label_fmt'] = label
        r['kind'] = kind
    return rows


def user_table(users, views, signins):
    """Users with their page views, sign-ins and failed sign-ins in the period, and when they were last seen."""
    def sub(qs, agg):
        return Coalesce(Subquery(qs.filter(user=OuterRef('pk')).order_by().values('user').annotate(x=agg).values('x')[:1],
                                 output_field=IntegerField()), Value(0))

    last_seen = Subquery(views.filter(user=OuterRef('pk')).order_by('-created_at').values('created_at')[:1])
    return (users.annotate(n_views=sub(views, Count('id')),
                           n_signins=sub(signins.filter(success=True), Count('id')),
                           n_failed=sub(signins.filter(success=False), Count('id')),
                           last_seen=last_seen)
            .select_related()
            .order_by('-n_views', '-n_signins', 'email'))


def top_pages(views, limit=15):
    rows = list(views.values('path', 'view_name').annotate(n=Count('id'), u=Count('user', distinct=True),
                                                            ms=Max('duration_ms')).order_by('-n')[:limit])
    top = rows[0]['n'] if rows else 1
    for r in rows:
        r['area'] = area_of(r['view_name'])
        r['pct'] = round(100 * r['n'] / top, 1)
    return rows


def areas(views):
    c = Counter()
    users = {}
    for r in views.values('view_name', 'user').annotate(n=Count('id')):
        a = area_of(r['view_name'])
        c[a] += r['n']
        users.setdefault(a, set()).add(r['user'])
    total = sum(c.values()) or 1
    top = max(c.values(), default=1)
    return [{'area': a, 'n': n, 'u': len(users[a]), 'share': round(100 * n / total, 1), 'pct': round(100 * n / top, 1)}
            for a, n in c.most_common()]


def browser(ua: str) -> str:
    """A short "Browser on System" from a user agent string."""
    ua = ua or ''
    b = ('Edge' if 'Edg/' in ua else 'Opera' if 'OPR/' in ua else 'Chrome' if 'Chrome/' in ua
         else 'Firefox' if 'Firefox/' in ua else 'Safari' if 'Safari/' in ua else '')
    s = ('Windows' if 'Windows' in ua else 'iPhone' if 'iPhone' in ua else 'iPad' if 'iPad' in ua
         else 'Android' if 'Android' in ua else 'Mac' if 'Mac OS' in ua else 'Linux' if 'Linux' in ua else '')
    return ' on '.join(x for x in (b, s) if x) or (ua[:40] if ua else '—')


def report_opens(users, since, user=None):
    """Power BI reports opened in the portal (powerbi ReportViewAuditLog), per report."""
    from apps.powerbi.embedded.models import ReportViewAuditLog
    qs = ReportViewAuditLog.objects.filter(created_at__gte=since, user__in=users)
    if user is not None:
        qs = qs.filter(user=user)
    return list(qs.values('report__name', 'report__slug')
                .annotate(n=Count('id', filter=Q(success=True)), failed=Count('id', filter=Q(success=False)),
                          u=Count('user', distinct=True), last=Max('created_at'))
                .order_by('-n')[:25])
