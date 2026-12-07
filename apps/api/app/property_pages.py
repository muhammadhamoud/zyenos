"""
Properties admin for the Angular app, part 2 of roadmap step 8b: the property page (details, attribute values, report
subscriptions, add an attribute, the read-only PMS property_def), a new property (from a PMS resort or by hand, with
its mappings) and loading properties from the Excel setup workbook (the Django pages properties:profile-update,
property-create, property-setup).

The Django views run as they are: run_view() puts the posted values on the Django request (with the forms' prefixes),
calls the view's own dispatch (its permission checks raise PermissionDenied, a 403 here), and takes the messages it
queued. A redirect means it saved: its URL becomes the next page. Otherwise the view's TemplateResponse carries its
bound forms in context_data, which are sent as JSON (forms_json.form_json) with their errors.

    GET  /api/app/properties/<id>/page/?edit=&next=&organization=&cluster=
    POST /api/app/properties/<id>/page/      {"details": {..}, "attributes": {..}, "reports": {..}}  save (Owner/Admin)
                                             {"add_attribute": {"label", "data_type", "choices_text"}}
    GET  /api/app/properties/new/?resort=&manual=1&organization=&cluster=
    POST /api/app/properties/new/?resort=|manual=1                                              (site owner)
    GET  /api/app/properties/setup/                                                             (site owner)
    POST /api/app/properties/setup/          JSON {"action": "generate", ..}: the workbook (.xlsx)
                                             multipart action=check|load, file, fill_gaps: the report
"""

from urllib.parse import parse_qs, urlsplit

from django.contrib.messages import get_messages
from django.http import QueryDict
from django.urls import reverse
from django.utils.datastructures import MultiValueDict
from rest_framework import status as http
from rest_framework.response import Response

from apps.api.app.forms_json import form_data, form_json
from apps.api.app.navigation import link, link_for_url
from apps.api.app.views import AppAPIView
from apps.properties.core import views as pv


def run_view(view_cls, request, data=None, files=None, init=None, **kwargs):
    """Run a Django view on this request (with `data` as its POST); (view, response, [(level, message)]).
    `init`: the view's as_view() arguments (e.g. {'kind': 'forecast'})."""
    dj = request._request
    if data is not None:
        dj.POST = data
        dj._files = files if files is not None else MultiValueDict()
    view = view_cls(**(init or {}))
    view.setup(dj, **kwargs)
    response = view.dispatch(dj, **kwargs)
    messages = [(m.level_tag, str(m)) for m in get_messages(dj)]
    return view, response, messages


def _merge(*dicts) -> QueryDict:
    out = QueryDict(mutable=True)
    for d in dicts:
        for key in d:
            out.setlist(key, d.getlist(key))
    return out


def _target(url) -> dict:
    """{route, href}: the Angular route of a Django URL when its page is ported, else the URL."""
    return link_for_url(url)


def _text(messages) -> str:
    return ' '.join(text for _, text in messages)


def _add_links(request, back_url, organization_id=None):
    """'Add organization' / 'Add cluster' from a form: their pages come back to back_url with the new one chosen."""
    from urllib.parse import urlencode
    org = link_for_url(f"{reverse('properties:organization-create')}?{urlencode({'next': back_url})}")
    q = {'next': back_url, **({'organization': organization_id} if organization_id else {})}
    cluster = link_for_url(f"{reverse('properties:cluster-create')}?{urlencode(q)}")
    return {'organization': org, 'cluster': cluster}


def _passed_query(request, keys) -> str:
    from urllib.parse import urlencode
    return urlencode({k: request.query_params[k] for k in keys if request.query_params.get(k)})


# ------------------------------------------------------------------------------------------------ the property page

class PropertyPageView(AppAPIView):
    def _json(self, request, view, ctx, pk):
        prop = view.property_obj
        details, form, reports, attribute_form = ctx['details_form'], ctx['form'], ctx['reports_form'], ctx['attribute_form']
        back = reverse('properties:profile-update', args=[pk])
        q = _passed_query(request, ('next',))
        return {
            'property': {'id': prop.pk, 'name': prop.name, 'organization': prop.organization.name,
                         'organization_id': prop.organization_id, 'cluster': prop.cluster.name if prop.cluster_id else '',
                         'resort': prop.resort or '', 'is_active': prop.is_active},
            'can_edit': view.can_edit, 'step': ctx.get('step') or '', 'site_owner_locked': bool(details.site_owner_locked),
            'details': {'form': form_json(details), 'rows': [
                {'name': r['name'], 'label': str(r['label']), 'display': r['display'], 'locked': r['locked'],
                 'fields': [f.name for f in r['fields']], 'add': r['add']} for r in details.rows()]},
            'attributes': {'form': form_json(form), 'rows': [
                {'name': r['field'].name, 'display': r['display'], 'opera': r['opera'], 'opera_column': r['attribute'].opera_column or ''}
                for r in form.rows()]},
            'reports': form_json(reports) if reports is not None else None,
            'subscriptions': [{'name': s['sub'].report_group.name, 'reports': s['sub'].n, 'current': s['current'],
                               'starts_on': s['sub'].starts_on.isoformat() if s['sub'].starts_on else None,
                               'ends_on': s['sub'].ends_on.isoformat() if s['sub'].ends_on else None}
                              for s in ctx['report_subscriptions']],
            'attribute_form': form_json(attribute_form) if view.can_edit else None,
            'open': ctx.get('open_attribute') or '',
            'opera': [[k, str(v)] for k, v in ctx['opera']],
            'links': {**_add_links(request, back + (f'?{q}' if q else ''), prop.organization_id),
                      'attributes': link('properties:attribute-list'), 'list': link('properties:profile-list')},
        }

    def get(self, request, pk):
        view, resp, _ = run_view(pv.PropertyProfileUpdateView, request, pk=pk)
        return Response(self._json(request, view, resp.context_data, pk))

    def post(self, request, pk):
        body = request.data
        if body.get('add_attribute') is not None:
            data = form_data(body['add_attribute'], 'new')
            data['add_attribute'] = '1'
        else:
            data = _merge(form_data(body.get('details'), 'details'), form_data(body.get('attributes')),
                          form_data(body.get('reports'), 'reports'))
        view, resp, messages = run_view(pv.PropertyProfileUpdateView, request, data=data, pk=pk)
        if resp.status_code in (301, 302):
            if 'add_attribute' in data:
                edit = parse_qs(urlsplit(resp.url).query).get('edit', [''])[0]
                return Response({'message': _text(messages), 'edit': f'attr_{edit}' if edit else ''})
            return Response({'message': _text(messages), 'next': _target(resp.url)})
        return Response(self._json(request, view, resp.context_data, pk), status=http.HTTP_400_BAD_REQUEST)


# ------------------------------------------------------------------------------------------------ a new property

class PropertyCreateView(AppAPIView):
    def _json(self, request, view, ctx):
        from apps.properties.core.forms import MAPPING_SOURCES
        q = _passed_query(request, ('resort', 'manual'))
        back = reverse('properties:property-create') + (f'?{q}' if q else '')
        if ctx.get('step') == 1:
            return {'step': 1, 'can_create_manually': bool(ctx.get('can_create_manually')),
                    'resorts': [{k: r.get(k) or '' for k in ('resort', 'name', 'chain_code', 'city', 'country_code', 'currency_code')}
                                for r in ctx.get('resorts') or []],
                    'setup': link('properties:property-setup'),
                    'import': link('properties:property-import')}
        from apps.properties.core.forms import can_manage_organization, standard_mapping_label
        form = ctx['form']
        org = form['organization'].value()
        orgs = form.fields['organization'].queryset.select_related('mapping_template', 'standard_organization') if 'organization' in form.fields else []
        # per organization: what *Organization standard* copies, and where to change it
        standards = {str(o.pk): {'label': standard_mapping_label(o),
                                 'edit': link('properties:organization-update', pk=o.pk) if can_manage_organization(request.user, o) else None}
                     for o in orgs}
        return {
            'org_standards': standards,
            'step': 2, 'manual': bool(view.manual), 'opera': {k: (view.opera or {}).get(k) or '' for k in ('resort', 'name')},
            'form': form_json(form), 'mapping_fields': list(form.MAPPING_FIELDS),
            'mapping_sources': [{'key': k, 'label': label, 'hint': hint} for k, label, hint in MAPPING_SOURCES],
            'can_add_organization': form.can_add_organization, 'can_add_cluster': form.can_add_cluster,
            'links': _add_links(request, back, org if str(org or '').isdigit() else None),
        }

    def get(self, request):
        view, resp, messages = run_view(pv.PropertyCreateView, request)
        if resp.status_code in (301, 302):   # a resort not in the PMS or already set up
            return Response({'message': _text(messages)}, status=http.HTTP_400_BAD_REQUEST)
        return Response(self._json(request, view, resp.context_data))

    def post(self, request):
        view, resp, messages = run_view(pv.PropertyCreateView, request, data=form_data(request.data))
        if resp.status_code in (301, 302):
            ok = getattr(getattr(view, 'object', None), 'pk', None)
            return Response({'message': _text(messages), 'next': _target(resp.url) if ok else None},
                            status=http.HTTP_200_OK if ok else http.HTTP_400_BAD_REQUEST)
        return Response(self._json(request, view, resp.context_data), status=http.HTTP_400_BAD_REQUEST)


# ------------------------------------------------------------------------------------------------ setup from Excel

def _report(report):
    if report is None:
        return None
    return {'errors': report.errors[:150], 'error_count': report.error_count, 'lines': report.lines, 'saved': report.saved,
            'created': report.created, 'updated': report.updated, 'unchanged': report.unchanged}


class PropertySetupView(AppAPIView):
    def _json(self, ctx, messages=()):
        from apps.properties.core.forms import MAPPING_SOURCES
        return {'gen': form_json(ctx['gen']), 'upload': form_json(ctx['upload']), 'report': _report(ctx.get('report')),
                'checked': bool(ctx.get('checked')), 'failure': ctx.get('failure') or '', 'message': _text(messages),
                'mapping_sources': [{'key': k, 'label': label, 'hint': hint} for k, label, hint in MAPPING_SOURCES],
                'back': link('properties:property-create')}

    def get(self, request):
        view, resp, _ = run_view(pv.PropertySetupView, request)
        return Response(self._json(resp.context_data))

    def post(self, request):
        if request.content_type.startswith('multipart/'):
            data = QueryDict(mutable=True)
            for key in request.data:
                if key not in request.FILES:
                    data.setlist(key, request.data.getlist(key))
            files = request.FILES
        else:
            data, files = form_data(request.data), None
        view, resp, messages = run_view(pv.PropertySetupView, request, data=data, files=files)
        if resp.status_code in (301, 302):
            return Response({'message': 'Choose generate, check or load.'}, status=http.HTTP_400_BAD_REQUEST)
        if not hasattr(resp, 'context_data'):
            return resp     # the generated workbook
        ctx = resp.context_data
        failed = bool(ctx.get('failure')) or (ctx.get('report') is None) or bool(ctx['report'].errors)
        return Response(self._json(ctx, messages), status=http.HTTP_400_BAD_REQUEST if failed else http.HTTP_200_OK)
