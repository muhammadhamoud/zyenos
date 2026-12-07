"""
Calendar of the Special days and Special events of one property: how the dated occurrences fall
together (a year as a timeline, a month as a calendar grid). Read-only; each bar links to the
occurrence's mapping page.
"""

from __future__ import annotations

import calendar as pycal
from collections import defaultdict
from datetime import date, timedelta

from django.urls import reverse
from django.views.generic import TemplateView

from apps.core.common.access import can_manage_mappings
from apps.core.common.http import parse_int
from apps.core.common.mixins import BreadcrumbMixin
from apps.properties.core.scope import get_scope
from apps.settings.mappings.data.calendars import canonical
from apps.settings.mappings.models import SpecialDayDetail, SpecialEventDetail
from apps.settings.mappings.views.common import MappingAccessMixin

DOMAINS = (
    ('special-days', 'Special days', SpecialDayDetail),
    ('special-events', 'Special events', SpecialEventDetail),
)

# Category colours (code of the category -> colour); anything else falls back by domain.
# Older long codes (PUBLIC, DISRUPTION, ...) are read through canonical().
COLORS = {
    'PUB': '#0d9488', 'REL': '#059669', 'SCH': '#0284c7', 'SEA': '#64748b',
    'DIS': '#dc2626',
    'EXH': '#7c3aed', 'SPT': '#ea580c', 'CITY': '#db2777', 'OTH': '#a16207',
}
FALLBACK = {'special-days': '#0f766e', 'special-events': '#6d28d9'}
SHOW = {'all': None, 'days': 'special-days', 'events': 'special-events'}


def _occurrences(prop, start, end, show):
    """Every occurrence overlapping start..end, as plain dicts (clipped to the window)."""
    items = []
    for key, label, model in DOMAINS:
        if SHOW[show] not in (None, key):
            continue
        qs = (model.objects.filter(property=prop, effective_from__isnull=False, effective_from__lte=end)
              .select_related('mapping', 'mapping__group').order_by('effective_from', 'code'))
        for d in qs:
            last = d.effective_to or d.effective_from
            if last < start:
                continue
            m = d.mapping
            g = m.group if m else None
            items.append({
                'domain': key, 'domain_label': label, 'pk': d.pk,
                'code': d.code, 'name': d.name or (m.name if m else d.code),
                'start': d.effective_from, 'end': last,
                'from': max(d.effective_from, start), 'to': min(last, end),
                'days': (last - d.effective_from).days + 1,
                'standard': m.name if m else 'Not mapped', 'standard_code': m.code if m else '',
                'category': g.name if g else 'No category', 'category_code': g.code if g else '',
                'color': (g and COLORS.get(canonical(g.code, category=True))) or FALLBACK[key],
                'estimated': bool((d.metadata or {}).get('estimated')),
                'disruption': bool(g and canonical(g.code, category=True) == 'DIS'),
            })
    return items


class SpecialCalendarView(MappingAccessMixin, BreadcrumbMixin, TemplateView):
    template_name = 'settings/mappings/calendar.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        req = self.request
        today = date.today()
        props = [p for p in get_scope(req).properties]
        with_dates = set(SpecialDayDetail.objects.filter(property__in=props, effective_from__isnull=False)
                         .values_list('property_id', flat=True).distinct())
        with_dates |= set(SpecialEventDetail.objects.filter(property__in=props, effective_from__isnull=False)
                          .values_list('property_id', flat=True).distinct())
        chips = [p for p in props if p.pk in with_dates]
        pid = parse_int(req.GET.get('property'))
        prop = next((p for p in props if p.pk == pid), None) or (chips[0] if chips else (props[0] if len(props) == 1 else None))

        year = parse_int(req.GET.get('year')) or today.year
        year = min(max(year, 2000), 2100)
        view = req.GET.get('view') if req.GET.get('view') in ('year', 'month') else 'year'
        month = parse_int(req.GET.get('month')) or (today.month if year == today.year else 1)
        month = min(max(month, 1), 12)
        show = req.GET.get('show') if req.GET.get('show') in SHOW else 'all'
        manage = can_manage_mappings(req.user)
        link = 'settings_mappings:detail-update' if manage else 'settings_mappings:detail-detail'

        ctx.update({
            'page_title': 'Special days & events calendar',
            'page_subtitle': 'How the special days and special events of a property fall together',
            'props': chips if chips else props[:1], 'prop': prop, 'others': max(len(props) - len(chips), 0),
            'show_options': [('all', 'All'), ('days', 'Special days'), ('events', 'Special events')],
            'year': year, 'years': [year - 1, year + 1], 'view': view, 'month': month, 'show': show,
            'month_date': date(year, month, 1), 'today': today,
            'months_nav': [{'n': i, 'label': pycal.month_abbr[i]} for i in range(1, 13)],
            'breadcrumbs': [
                ('Dashboard', reverse('analytics:metrics')), ('Settings', ''),
                ('Mappings', reverse('settings_mappings:overview')), ('Calendar', ''),
            ],
        })
        if prop is None:
            return ctx

        if view == 'year':
            start, end = date(year, 1, 1), date(year, 12, 31)
        else:
            start = date(year, month, 1)
            end = date(year, month, pycal.monthrange(year, month)[1])
        items = _occurrences(prop, start, end, show)
        for it in items:
            it['url'] = reverse(link, kwargs={'domain': it['domain'], 'pk': it['pk']})

        # how many things on each day (the "all together" strip, and the busiest days)
        per_day = defaultdict(list)
        for it in items:
            d = it['from']
            while d <= it['to']:
                per_day[d].append(it)
                d += timedelta(days=1)

        ctx['count'] = len(items)
        ctx['legend'] = sorted({(it['domain_label'], it['category'], it['color']) for it in items})
        ctx['estimated'] = sum(it['estimated'] for it in items)
        if view == 'year':
            ctx.update(self._year(items, per_day, year, today))
        else:
            ctx.update(self._month(per_day, year, month, today))
        return ctx

    @staticmethod
    def _year(items, per_day, year, today):
        n = 366 if pycal.isleap(year) else 365
        jan1 = date(year, 1, 1)

        def pct(d):
            return round((d - jan1).days * 100 / n, 3)

        for it in items:
            it['left'] = pct(it['from'])
            it['width'] = max(round(((it['to'] - it['from']).days + 1) * 100 / n, 3), 0.35)
        # rows: domain > category > standard day/event; occurrences of one standard share a row
        tree = {}
        for it in items:
            dom = tree.setdefault(it['domain_label'], {})
            cat = dom.setdefault((it['category'], it['color']), {})
            cat.setdefault(it['standard'], []).append(it)
        groups = []
        for dom, cats in tree.items():
            g = {'label': dom, 'categories': []}
            for (cat, color), stds in sorted(cats.items()):
                g['categories'].append({'label': cat, 'color': color,
                                        'rows': [{'label': s, 'items': v} for s, v in sorted(stds.items(), key=lambda kv: kv[1][0]['from'])]})
            groups.append(g)
        months = []
        for m in range(1, 13):
            d = date(year, m, 1)
            months.append({'label': pycal.month_abbr[m], 'left': pct(d), 'n': m,
                           'width': round(pycal.monthrange(year, m)[1] * 100 / n, 3)})
        top = max((len(v) for v in per_day.values()), default=0)
        density = []
        d = jan1
        while d.year == year:
            k = len(per_day.get(d, ()))
            if k:
                density.append({'left': pct(d), 'width': round(100 / n, 3), 'k': k, 'date': d,
                                'alpha': round(0.25 + 0.75 * k / top, 2),
                                'names': ', '.join(sorted({i['name'] for i in per_day[d]}))})
            d += timedelta(days=1)
        busiest = sorted(per_day.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]
        return {
            'groups': groups, 'months': months, 'density': density, 'top': top,
            'today_left': pct(today) if today.year == year else None,
            'busiest': [{'date': d, 'items': v} for d, v in busiest if len(v) > 1],
        }

    @staticmethod
    def _month(per_day, year, month, today):
        weeks = []
        for week in pycal.Calendar(firstweekday=0).monthdatescalendar(year, month):
            weeks.append([{'date': d, 'out': d.month != month, 'today': d == today, 'weekend': d.weekday() >= 5,
                           'items': per_day.get(d, []) if d.month == month else []} for d in week])
        prev = date(year, month, 1) - timedelta(days=1)
        nxt = date(year, month, 28) + timedelta(days=7)
        return {'weeks': weeks, 'weekdays': [pycal.day_abbr[i] for i in range(7)],
                'prev': prev.replace(day=1), 'next': nxt.replace(day=1)}
