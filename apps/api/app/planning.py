"""
Budget and Forecast for the Angular app (roadmap step 12): the Budget / Forecast page (setup steps, versions, new
version, the chart), a version (figures, file load, daily phasing, approval and activation, database), the editor
and the system forecast (the Django pages budget:* and forecast:*).

The Django views do the work, as they are: run_view() runs the view on this request (its permission checks raise
PermissionDenied, a 403 here) and takes the messages it queued. A page view's TemplateResponse carries its context,
which is sent as JSON; an action's redirect means it ran, and its messages say how. Budget and the user forecast are
the same views with another `kind` (BudgetVersion.Kind), as in apps/planning/forecast/urls.py.

The editor's grid and the chart's days are already JSON: the Angular pages call the Django URLs (budget:grid,
budget:trend-days and the forecast ones) directly, so they stay one implementation.

    GET  /api/app/planning/<kind>/?year=                          the Budget / Forecast page    kind: budget | forecast | actual
    POST /api/app/planning/<kind>/versions/new/                   {scope, organization, cluster, property, name, year, copy_from, percent, description}
    GET  /api/app/planning/<kind>/template/?year=&granularity=&version=    the template (.xlsx), or a message
    GET  /api/app/planning/<kind>/versions/<id>/                  a version
    POST /api/app/planning/<kind>/versions/<id>/action/           {action, note, property, method, w0..w6}
    POST /api/app/planning/<kind>/versions/<id>/upload/           multipart: file
    GET  /api/app/planning/<kind>/versions/<id>/editor/?property= the editor's frame (the grid is budget:grid)
    GET  /api/app/planning/forecast/system/?property=&view=&by=&metric=&month=
    POST /api/app/planning/forecast/system/run/                   {property}
    POST /api/app/planning/forecast/system/apply/                 {property, version, from_month}
"""

from urllib.parse import urlencode

from django.http import QueryDict
from django.urls import reverse
from rest_framework import status as http
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.api.app.forms_json import form_data
from apps.api.app.navigation import link, link_for_url
from apps.api.app.property_pages import run_view
from apps.api.app.views import AppAPIView
from apps.planning.budget import views as bv
from apps.planning.budget.models import BudgetVersion
from apps.planning.budget.plan import PLANS
from apps.planning.forecast import views as fv

KINDS = {'budget': BudgetVersion.Kind.BUDGET, 'forecast': BudgetVersion.Kind.FORECAST, 'actual': BudgetVersion.Kind.ACTUAL}


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise NotFound('Unknown plan.')
    return KINDS[kind]


def _who(user) -> str:
    return (user.get_full_name() or user.email) if user else ''


def _iso(x):
    return x.isoformat() if x else None


def _plan(plan) -> dict:
    return {'kind': plan.kind, 'label': plan.Label, 'noun': plan.noun, 'noun_plural': plan.noun_plural,
            'label_plural': plan.Label_plural, 'is_forecast': plan.is_forecast, 'is_actual': plan.is_actual}


def _version(v, plan) -> dict:
    return {
        'id': v.pk, 'name': v.name, 'year': v.year, 'description': v.description or '',
        'scope': v.scope, 'scope_display': v.get_scope_display(), 'target_name': v.target_name, 'scope_label': v.scope_label,
        'status': v.status, 'status_display': v.get_status_display(), 'is_active': v.is_active, 'is_editable': v.is_editable,
        'awaiting_approval': v.awaiting_approval, 'submitted_at': _iso(v.submitted_at), 'submitted_by': _who(v.submitted_by),
        'submit_note': v.submit_note, 'review_note': v.review_note, 'reviewed_by': _who(v.reviewed_by),
        'approved_at': _iso(v.approved_at), 'approved_by': _who(v.approved_by), 'updated_at': _iso(v.updated_at),
        'based_on': {'name': v.based_on.name, 'year': v.based_on.year} if v.based_on_id else None,
        'n_props': getattr(v, 'n_props', None), 'n_lines': getattr(v, 'n_lines', None),
        'open': link(plan.u['version'], pk=v.pk), 'editor': link(plan.u['editor'], pk=v.pk),
    }


def _messages(messages) -> tuple[str, str]:
    """(level, text) of what a Django view queued: error wins, then success, info."""
    levels = [lvl for lvl, _ in messages]
    level = 'error' if 'error' in levels else ('success' if 'success' in levels else (levels[0] if levels else 'info'))
    return level, ' '.join(text for _, text in messages)


def _target(url):
    """{route, href} (and the #fragment) of a Django URL a view redirected to."""
    path, _, fragment = (url or '').partition('#')
    target = link_for_url(path)
    if fragment:
        target = {k: (v + '#' + fragment if v else v) for k, v in target.items()}
    return target


def _outcome(resp, messages, ok_status=http.HTTP_200_OK):
    """An action's answer: its message, the page it went to, 400 when it refused."""
    level, text = _messages(messages)
    nxt = _target(resp.url) if resp.status_code in (301, 302) else {'route': None, 'href': None}
    return Response({'level': level, 'message': text, 'next': nxt},
                    status=http.HTTP_400_BAD_REQUEST if level == 'error' else ok_status)


def _mapping_links() -> dict:
    return {
        'segments': link_for_url(reverse('settings_mappings:detail-list', kwargs={'domain': 'segmentations'}) + '?unmapped=on'),
        'special_days': link('settings_mappings:domain-list', domain='special-days'),
        'special_events': link('settings_mappings:domain-list', domain='special-events'),
        'calendar': link('settings_mappings:calendar'),
    }


# ------------------------------------------------------------------------------------------------ the page

class PlanHomeView(AppAPIView):
    def get(self, request, kind):
        k = _kind(kind)
        plan = PLANS[k]
        if plan.is_forecast:
            view, resp, _ = run_view(fv.ForecastHomeView, request)
        else:
            view, resp, _ = run_view(bv.BudgetHomeView, request, init={'kind': k})
        c = resp.context_data
        open_by_property = {b['property'].pk: link(plan.u['editor'], pk=b['version'].pk)
                            for b in c['by_property'] if b['version']}
        props = c['scope_props']
        data = {
            'plan': _plan(plan), 'year': c['year'], 'years': c['years'], 'scope_label': c['scope_label'],
            'scope_count': len(props), 'budget_count': len(c['budget_props']),
            'steps': c['steps'], 'can_edit': c['can_edit'], 'can_approve': c['can_approve'],
            'versions': [_version(v, plan) for v in c['versions']],
            'draft_ids': [v.pk for v in c['draft_versions']],
            'new': {
                'organizations': [{'id': o.pk, 'name': o.name} for o in c['organizations']],
                'clusters': [{'id': x.pk, 'name': x.name + (f' · {x.organization.name}' if len(c['organizations']) > 1 else '')}
                             for x in c['clusters']],
                'properties': [{'id': p.pk, 'name': f'{p.resort} · {p.name}'} for p in c['own_properties']],
                'default_property': c['default_property'],
                'copy_sources': [{'value': str(v.pk), 'name': f'Copy of {v.name} ({v.year} · {v.scope_label})'} for v in c['copy_sources']],
                'budget_sources': [{'value': f'budget:{v.pk}', 'name': f'Copy of budget {v.name} ({v.year} · {v.scope_label})'}
                                   for v in (c['budget_sources'] or [])],
            },
            'segments': [{'resort': r['property'].resort, 'name': r['property'].name, 'segments': r['segments']} for r in c['seg_rows']],
            'extra_labels': [str(x) for x in c['extra_labels']],
            'chart': c['chart'] if c['chart'] and c['chart'].get('properties') else None,
            'chart_open': {str(pid): lk for pid, lk in open_by_property.items()},
            'no_budget': [p.resort for p in c['no_budget']],
            'days_url': reverse(plan.u['trend_days']),
            'links': _mapping_links(),
        }
        if plan.is_actual:
            data['adjustments'] = c['adjustments']
        if plan.is_forecast:
            data['system'] = {
                'rows': [self._system_row(r) for r in c['system_rows']], 'without': c['system_without'],
                'running': bool(c['system_job']), 'can_run': c['can_run'], 'open': link('forecast:system'),
            }
        return Response(data)

    @staticmethod
    def _system_row(r) -> dict:
        p, run = r['property'], r['run']
        out = {'id': p.pk, 'resort': p.resort, 'name': p.name, 'stale': r['stale'], 'suspect': r.get('suspect') or [],
               'open': link_for_url(reverse('forecast:system') + f'?property={p.pk}'), 'run': None}
        if run:
            out['run'] = {'as_of': _iso(run.as_of), 'currency': run.currency, 'd30': r['d30'], 'd90': r['d90'],
                          'methods': [[b, fv.METHOD_HEADS.get(m, m), m] for b, m in run.methods.items()]}
        return out


class VersionCreateView(AppAPIView):
    def post(self, request, kind):
        k = _kind(kind)
        _, resp, messages = run_view(bv.VersionCreateView, request, data=form_data(request.data), init={'kind': k})
        return _outcome(resp, messages)


class TemplateView(AppAPIView):
    """The template, built at once (the file), or queued in the background or refused (a message)."""

    def get(self, request, kind):
        k = _kind(kind)
        _, resp, messages = run_view(bv.TemplateDownloadView, request, init={'kind': k})
        if resp.status_code not in (301, 302):
            return resp      # the workbook
        level, text = _messages(messages)
        return Response({'level': level, 'message': text},
                        status=http.HTTP_400_BAD_REQUEST if level == 'error' else http.HTTP_202_ACCEPTED)


# ------------------------------------------------------------------------------------------------ a version

class VersionView(AppAPIView):
    def get(self, request, kind, pk):
        k = _kind(kind)
        plan = PLANS[k]
        view, resp, _ = run_view(bv.VersionDetailView, request, init={'kind': k}, pk=pk)
        c = resp.context_data
        v = c['version']
        published = dict(c['published'])
        published['published_at'] = _iso(published.get('published_at'))
        result = c['upload_result']
        return Response({
            'plan': _plan(plan), 'version': _version(v, plan),
            'steps': c['steps'], 'guide': c['guide'], 'has_figures': c['has_figures'], 'by_day': c['by_day'],
            'rows': [{'id': r['property'].pk, 'resort': r['property'].resort, 'name': r['property'].name, 'lines': r['lines'],
                      'granularity': r['granularity'], 'phasing': r['phasing'], 'currency': r['currency'], 'currencies': r['currencies'],
                      'nights': r['nights'], 'room': r['room'], 'total': r['total'], 'adr': r['adr'],
                      'editor': link_for_url(reverse(plan.u['editor'], kwargs={'pk': v.pk}) + f"?property={r['property'].pk}")}
                     for r in c['rows']],
            'uploads': [{'file_name': u.file_name, 'rows': u.rows, 'properties': u.properties, 'granularity': u.granularity,
                         'created_at': _iso(u.created_at), 'by': _who(u.uploaded_by)} for u in c['uploads']],
            'can_edit': c['can_edit'], 'can_approve': c['can_approve'], 'can_delete': c['can_delete'], 'is_older': c['is_older'],
            'can_publish': c['can_publish'], 'approvers': [_who(u) for u in c['approvers']],
            'upload_result': result, 'busy': {kind_: True for kind_ in c['busy']},
            'published': published, 'db_current': c['db_current'],
            'phasing_methods': [[value, str(label)] for value, label in c['phasing_methods']], 'weekdays': c['weekdays'],
            'home': link(plan.u['home']),
        })


class VersionActionView(AppAPIView):
    def post(self, request, kind, pk):
        k = _kind(kind)
        data = form_data({key: value for key, value in request.data.items() if key != 'next'})
        _, resp, messages = run_view(bv.VersionActionView, request, data=data, init={'kind': k}, pk=pk)
        return _outcome(resp, messages)


class VersionUploadView(AppAPIView):
    def post(self, request, kind, pk):
        k = _kind(kind)
        data = QueryDict(mutable=True)
        for key in request.data:
            if key not in request.FILES:
                data.setlist(key, request.data.getlist(key))
        _, resp, messages = run_view(bv.VersionUploadView, request, data=data, files=request.FILES, init={'kind': k}, pk=pk)
        return _outcome(resp, messages)


class EditorView(AppAPIView):
    def get(self, request, kind, pk):
        k = _kind(kind)
        plan = PLANS[k]
        view, resp, _ = run_view(bv.EditorView, request, init={'kind': k}, pk=pk)
        c = resp.context_data
        v, prop = c['version'], c['prop']
        return Response({
            'plan': _plan(plan), 'version': _version(v, plan),
            'properties': [{'id': p.pk, 'resort': p.resort, 'name': p.name} for p in c['properties']],
            'property': {'id': prop.pk, 'resort': prop.resort, 'name': prop.name} if prop else None,
            'can_edit': c['can_edit'], 'month_names': c['month_names'],
            'grid': reverse(plan.u['grid'], kwargs={'pk': v.pk}),
        })


# ------------------------------------------------------------------------------------------------ system forecast

class SystemForecastView(AppAPIView):
    def get(self, request):
        view, resp, _ = run_view(fv.SystemForecastView, request)
        c = resp.context_data
        prop, run = c['prop'], c['run']
        return Response({
            'property': {'id': prop.pk, 'resort': prop.resort, 'name': prop.name} if prop else None,
            'properties': [{'id': p.pk, 'resort': p.resort} for p in c['props']],
            'run': {'as_of': _iso(run.as_of), 'horizon_days': run.horizon_days, 'created_at': _iso(run.created_at),
                    'currency': run.currency, 'training_rows': (run.info or {}).get('training_rows'),
                    'features': (run.info or {}).get('features')} if run else None,
            'view': c['view'], 'by': c['by'], 'metric': c['metric'], 'table': c['table'], 'sums': c['sums'],
            'month': _iso(c['month']), 'months': [_iso(m) for m in c['months']],
            'drafts': [{'id': v.pk, 'name': f'{v.name} ({v.year} · {v.scope_label})'} for v in c['drafts']],
            'metrics_rows': c['metrics_rows'], 'method_heads': c['method_heads'], 'importance': c['importance'],
            'metric_choices': c['metric_choices'], 'month_options': c['month_options'], 'this_month': c['this_month'],
            'suspect': c['suspect'], 'running': bool(c['job']), 'can_run': c['can_run'],
            'history': [{'as_of': _iso(h.as_of), 'created_at': _iso(h.created_at), 'by': _who(h.created_by),
                         'seconds': (h.info or {}).get('seconds'), 'is_latest': h.is_latest} for h in c['history']],
            'links': {**_mapping_links(), 'home': link('forecast:home'),
                      'calendar_property': link_for_url(reverse('settings_mappings:calendar') + (f'?{urlencode({"property": prop.pk})}' if prop else ''))},
        })


class SystemRunView(AppAPIView):
    def post(self, request):
        data = form_data({'property': request.data.get('property') or ''})
        _, resp, messages = run_view(fv.SystemRunView, request, data=data)
        return _outcome(resp, messages)


class SystemApplyView(AppAPIView):
    def post(self, request):
        data = form_data({key: request.data.get(key) for key in ('property', 'version', 'from_month')})
        _, resp, messages = run_view(fv.SystemApplyView, request, data=data)
        return _outcome(resp, messages)
