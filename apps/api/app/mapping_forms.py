"""
Mapping forms and pages for the Angular app (roadmap step 11c): the create and edit forms of every level, the code
pages, the hierarchy tree, copy between properties, standard mappings and the special days calendar.

The Django views do the work, as in mapping_lists.py: this module sets them up and calls their own methods (form
class, initial values, queryset scoped to the user, success URL, tree data, calendar context, StandardMappingView
preview/start_apply, BulkMappingCopyView.run), so both front ends save the same way. A Django form travels as JSON
(form_json): each field's kind, value, choices, help, disabled flag and errors; the Angular page draws it.

    GET    /api/app/mappings/<domain>/<level>/new/?property=   the empty form (choices of that property)
    POST   /api/app/mappings/<domain>/<level>/new/             create            (Owner/Admin)
    GET    /api/app/mappings/<domain>/<level>/<id>/edit/       the filled form   (Owner/Admin)
    POST   /api/app/mappings/<domain>/<level>/<id>/edit/       save              (Owner/Admin)
    GET    /api/app/mappings/<domain>/<level>/<id>/            a standard code or source code page (mapping, detail)
    DELETE /api/app/mappings/<domain>/<level>/<id>/            delete a group, category or standard code (Owner/Admin)
    GET    /api/app/mappings/<domain>/tree/?property=          the hierarchy of one property
    GET    /api/app/mappings/calendar/?property=&year=&view=&month=&show=
    GET    /api/app/mappings/standard/   POST {template, remember, action: preview|apply}   (Owner/Admin)
    GET    /api/app/mappings/copy/       POST the copy form                                  (Owner/Admin)

Saving keeps the list's filters: the page posts with the list's query (?q=&property=...), and the answer's `next`
is the Django success URL with those filters, as an Angular route.
"""

import datetime
import json

from django import forms
from django.db.models import ProtectedError
from django.http import QueryDict
from rest_framework import status as http
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.api.app.mapping_lists import LEVELS, _config, _has
from apps.api.app.mappings import MappingsAPIView, _scope_json
from apps.api.app.navigation import link, link_for_url
from apps.core.common.access import can_manage_mappings
from apps.settings.mappings.forms.common import is_from_opera
from apps.settings.mappings.templatetags.mapping_extras import STATUS_FIELDS, choice_label
from apps.settings.mappings.views import common as v

FORM_VIEWS = {   # level -> (create view, update view, delete view)
    'group': (v.DomainGroupCreateView, v.DomainGroupUpdateView, v.DomainGroupDeleteView),
    'category': (v.DomainCategoryCreateView, v.DomainCategoryUpdateView, v.DomainCategoryDeleteView),
    'mapping': (v.DomainMappingCreateView, v.DomainMappingUpdateView, v.DomainMappingDeleteView),
    'detail': (v.DomainDetailCreateView, v.DomainDetailUpdateView, None),
}
RECORD_VIEWS = {'mapping': v.DomainMappingDetailView, 'detail': v.DomainDetailDetailView}
MAPPED_CODES_SHOWN = 200


# ---------------------------------------------------------------------------------------------------- form as JSON

def _kind(field) -> str:
    w = field.widget
    if isinstance(w, forms.HiddenInput):
        return 'hidden'
    if isinstance(w, forms.CheckboxInput):
        return 'checkbox'
    if isinstance(w, (forms.CheckboxSelectMultiple, forms.SelectMultiple)):
        return 'multi'
    if isinstance(w, forms.RadioSelect):
        return 'radio'
    if isinstance(field, forms.ChoiceField):
        return 'select'
    if isinstance(field, forms.DateField):
        return 'date'
    if isinstance(field, (forms.IntegerField, forms.DecimalField, forms.FloatField)):
        return 'number'
    if isinstance(w, forms.Textarea):
        return 'textarea'
    return 'text'


def _value(value, kind):
    if kind == 'checkbox':
        return bool(value)
    if kind == 'multi':
        return [str(x) for x in (value or [])]
    if value is None:
        return ''
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()[:10]
    return str(getattr(value, 'pk', value))


def form_json(form, labels=None) -> dict:
    """Every visible field of a Django form: what the Angular form needs to draw it, with the bound errors."""
    labels = labels or {}
    fields = []
    for name, field in form.fields.items():
        kind = _kind(field)
        if kind == 'hidden':
            continue
        out = {
            'name': name, 'label': labels.get(name) or str(field.label or name.replace('_', ' ').capitalize()),
            'kind': kind, 'value': _value(form[name].value(), kind), 'required': field.required,
            'disabled': field.disabled, 'help': str(field.help_text or ''),
            'errors': [str(e) for e in form.errors.get(name, [])],
            'status': name in STATUS_FIELDS, 'wide': kind == 'textarea' or name == 'notes',
        }
        if kind in ('select', 'multi', 'radio'):
            out['choices'] = [{'value': str(val), 'label': str(label)} for val, label in field.choices if str(val) != '']
            out['empty'] = str(getattr(field, 'empty_label', None) or '') if kind == 'select' else ''
        if getattr(field, 'max_length', None):
            out['max_length'] = field.max_length
        fields.append(out)
    return {'fields': fields, 'errors': [str(e) for e in form.non_field_errors()]}


def form_data(data) -> QueryDict:
    """The JSON body as the POST data a Django form expects (a ticked box is 'on', an unticked one is left out)."""
    qd = QueryDict(mutable=True)
    for key, value in (data or {}).items():
        if value is None or value is False:
            continue
        if value is True:
            qd[key] = 'on'
        elif isinstance(value, list):
            qd.setlist(key, [str(x) for x in value])
        else:
            qd[key] = str(value)
    return qd


def _route(url: str | None) -> str | None:
    """The Angular route of a Django URL (with its query), or the URL itself when its page is not ported."""
    target = link_for_url(url)
    return target['route'] or target['href']


def _domain(domain, config) -> dict:
    return {'key': domain, 'label': config['label'], 'group_label': config.get('group_label') or 'Group',
            'has_group': bool(config.get('has_group')), 'has_category': bool(config.get('has_category')),
            'two_level': bool(config.get('two_level'))}


# ---------------------------------------------------------------------------------------------------- forms

class MappingFormView(MappingsAPIView):
    """Create (pk None) or edit one row of a level, through the Django create/update view of that level."""

    def _setup(self, request, domain, level, pk):
        self.require_manage(request)
        config = _config(domain)
        if level not in FORM_VIEWS or not _has(config, LEVELS[level][1]):
            raise NotFound('This mapping type has no such level.')
        view = FORM_VIEWS[level][1 if pk else 0]()
        view.setup(request._request, domain=domain, **({'pk': pk} if pk else {}))
        obj = None
        if pk:
            obj = view.get_queryset().filter(pk=pk).first()
            if obj is None:
                raise NotFound('Row not found.')
        view.object = obj
        return config, view, obj

    def _form(self, request, view, obj, data=None):
        initial = {} if obj else view.get_initial()
        prop = request.query_params.get('property')
        if not obj and prop and prop.isdigit():
            initial['property'] = int(prop)
        return view.get_form_class()(data=data, instance=obj, initial=initial, actor=request.user)

    def _payload(self, domain, level, config, view, obj, form):
        detail_route = link(f'settings_mappings:{LEVELS[level][4]}', domain=domain, pk=obj.pk)['route'] if obj and LEVELS[level][4] else None
        return {
            'domain': _domain(domain, config), 'level': level, 'id': obj.pk if obj else None,
            'title': view.page_title, 'form': form_json(form, STATUS_FIELDS),
            'from_database': bool(obj is not None and is_from_opera(obj)),
            'can_delete': obj is not None and FORM_VIEWS[level][2] is not None,
            'back': _route(view.get_root_list_url_with_filters() if level in ('mapping', 'detail')
                           else view.get_success_url_with_filters(f'settings_mappings:{LEVELS[level][2]}', domain=domain)),
            'view': detail_route,
        }

    def get(self, request, domain, level, pk=None):
        config, view, obj = self._setup(request, domain, level, pk)
        return Response(self._payload(domain, level, config, view, obj, self._form(request, view, obj)))

    def post(self, request, domain, level, pk=None):
        config, view, obj = self._setup(request, domain, level, pk)
        locked = {name for name, f in self._form(request, view, obj).fields.items() if f.disabled}
        # A locked field (a saved row's property, a synced code) keeps its value whatever is posted.
        form = self._form(request, view, obj, data=form_data({k: x for k, x in request.data.items() if k not in locked}))
        if not form.is_valid():
            return Response(self._payload(domain, level, config, view, obj, form), status=http.HTTP_400_BAD_REQUEST)
        instance = form.instance
        if hasattr(instance, 'created_by') and not instance.pk:
            instance.created_by = request.user
        if hasattr(instance, 'updated_by'):
            instance.updated_by = request.user
        view.reset_review_required_if_present(form)   # saving the form is the review, as on the Django page
        view.object = form.save()
        return Response({'id': view.object.pk, 'message': view.success_message, 'next': _route(view.get_success_url())})


# ---------------------------------------------------------------------------------------------------- code pages

def _named(obj):
    return {'code': obj.code, 'name': getattr(obj, 'name', '') or ''} if obj is not None else None


def _path(config, level, o) -> list:
    """Where a row sits: group > category > standard code (each {label, code, name} or None)."""
    def parent_of(mapping):
        if mapping is None:
            return None, None
        if config.get('has_category'):
            category = getattr(mapping, 'category', None)
            return getattr(category, 'group', None), category
        return getattr(mapping, 'group', None), None

    out = []
    if level == 'detail':
        mapping = o.mapping
        if config['key'] == 'rate-codes':
            seg = mapping.mapping if mapping is not None else None
            category = getattr(seg, 'category', None)
            out = [('Segment group', getattr(category, 'group', None)), ('Segment category', category),
                   ('Standard segment', seg), ('Market segment', mapping), ('Origin', o.origin)]
        else:
            group, category = parent_of(mapping)
            if config.get('has_group'):
                out.append((config.get('group_label') or 'Group', group))
            if config.get('has_category'):
                out.append(('Category', category))
            out.append((f"Standard {config['label'].lower()}", mapping))
    else:
        group, category = parent_of(o)
        if config.get('has_group'):
            out.append((config.get('group_label') or 'Group', group))
        if config.get('has_category'):
            out.append(('Category', category))
    return [{'label': label, 'value': _named(obj)} for label, obj in out]


class MappingRecordView(MappingsAPIView):
    def get(self, request, domain, level, pk):
        config = _config(domain)
        if level not in RECORD_VIEWS or not _has(config, LEVELS[level][1]):
            raise NotFound('This mapping type has no such page.')
        view = RECORD_VIEWS[level]()
        view.setup(request._request, domain=domain, pk=pk)
        o = view.get_queryset().filter(pk=pk).first()
        if o is None:
            raise NotFound('Row not found.')
        q = view.get_persistent_querystring()
        edit = link(f'settings_mappings:{LEVELS[level][3]}', domain=domain, pk=o.pk)
        data = {
            'domain': _domain(domain, config), 'level': level, 'id': o.pk,
            'code': o.code, 'name': getattr(o, 'name', '') or '', 'description': getattr(o, 'description', '') or '',
            'property': o.property.name, 'active': bool(o.is_active), 'sort_order': getattr(o, 'sort_order', None),
            'path': _path(config, level, o),
            'can_manage': can_manage_mappings(request.user),
            'edit': (edit['route'] + (f'?{q}' if q else '')) if edit['route'] else None,
            'back': _route(view.get_root_list_url_with_filters() if level == 'detail'
                           else view.get_success_url_with_filters('settings_mappings:domain-list', domain=domain)),
        }
        if level == 'detail':
            data.update({
                'source_system': getattr(o.source_system, 'name', '') if getattr(o, 'source_system_id', None) else '',
                'notes': o.notes or '', 'review': bool(o.is_review_required),
                'effective_from': o.effective_from.isoformat() if o.effective_from else None,
                'effective_to': o.effective_to.isoformat() if o.effective_to else None,
                'from_database': is_from_opera(o), 'synced_at': o.synced_at.isoformat() if o.synced_at else None,
                'mapped': choice_label(o.mapping) if o.mapping_id else None,
                'rooms': getattr(o, 'number_of_rooms', None),
            })
        else:
            detail_model = config.get('detail_model')
            codes, total = [], 0
            if detail_model is not None:
                qs = detail_model.objects.filter(mapping=o).order_by('code')
                total = qs.count()
                for d in qs[:MAPPED_CODES_SHOWN]:
                    codes.append({'id': d.pk, 'code': d.code, 'name': d.name or '', 'active': bool(d.is_active),
                                  'review': bool(d.is_review_required),
                                  'route': link('settings_mappings:detail-detail', domain=domain, pk=d.pk)['route']})
            data.update({'codes': codes, 'codes_total': total, 'has_details': detail_model is not None})
        return Response(data)

    def delete(self, request, domain, level, pk):
        self.require_manage(request)
        config = _config(domain)
        cls = FORM_VIEWS.get(level, (None, None, None))[2]
        if cls is None or not _has(config, LEVELS[level][1]):
            raise NotFound('This row cannot be deleted here.')
        view = cls()
        view.setup(request._request, domain=domain, pk=pk)
        obj = view.get_queryset().filter(pk=pk).first()
        if obj is None:
            raise NotFound('Row not found.')
        try:
            obj.delete()
        except ProtectedError:
            return Response({'message': 'This record cannot be deleted because other records use it. Move or delete those first.'},
                            status=http.HTTP_400_BAD_REQUEST)
        return Response({'message': f"{config['label']} {level} deleted.", 'next': _route(view.get_success_url())})


# ---------------------------------------------------------------------------------------------------- hierarchy

def _tree_links(nodes):
    for n in nodes:
        n['edit'] = link_for_url(n.pop('edit_url', None)) if n.get('edit_url') else None
        n.pop('can_manage', None)
        _tree_links(n.get('children') or [])
    return nodes


class MappingTreeView(MappingsAPIView):
    def get(self, request, domain):
        from apps.settings.mappings.views.hierarchy import DomainHierarchyTreeDataView
        config = _config(domain)
        if domain != 'rate-codes' and not config.get('has_group'):
            raise NotFound('This mapping type has no hierarchy.')
        django_request = request._request
        ctx = v.hierarchy_property_context(django_request)
        selected = ctx['selected_property_id']
        results = []
        if selected:
            get = django_request.GET.copy()
            get['property_id'] = str(selected)
            django_request.GET = get
            view = DomainHierarchyTreeDataView()
            view.setup(django_request, domain=domain)
            results = json.loads(view.get(django_request).content)['results']
        levels = ['Segment group', 'Segment category', 'Market segment', 'Rate code'] if domain == 'rate-codes' else \
            [config.get('group_label') or 'Group'] + (['Category'] if config.get('has_category') else []) + \
            ['Standard code'] + (['Source code'] if config.get('has_details') else [])
        list_link = link(f"settings_mappings:{'detail-list' if config.get('has_details') else 'domain-list'}", domain=domain)
        return Response({
            'domain': _domain(domain, config), 'levels': levels,
            'properties': [{'id': p.pk, 'name': p.name, 'resort': p.resort or ''} for p in ctx['properties']],
            'property': selected, 'tree': _tree_links(results),
            'can_manage': can_manage_mappings(request.user), 'list': list_link['route'],
        })


# ---------------------------------------------------------------------------------------------------- calendar

def _plain(value):
    """The calendar context as JSON: dates as ISO strings, properties as {id, name, resort}, item URLs as links."""
    from apps.properties.core.models import Property
    if isinstance(value, dict):
        out = {k: _plain(x) for k, x in value.items() if k != 'url'}
        if 'url' in value:
            out['link'] = link_for_url(value['url'])
        return out
    if isinstance(value, (list, tuple)):
        return [_plain(x) for x in value]
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()[:10]
    if isinstance(value, Property):
        return {'id': value.pk, 'name': value.name, 'resort': value.resort or ''}
    return value


CALENDAR_KEYS = ('props', 'prop', 'others', 'show_options', 'year', 'years', 'view', 'month', 'show', 'month_date', 'today',
                 'months_nav', 'count', 'legend', 'estimated', 'groups', 'months', 'density', 'top', 'today_left', 'busiest',
                 'weeks', 'weekdays', 'prev', 'next')


class MappingCalendarView(MappingsAPIView):
    def get(self, request):
        from apps.settings.mappings.views.calendar import SpecialCalendarView
        view = SpecialCalendarView()
        view.setup(request._request)
        ctx = view.get_context_data()
        data = {k: _plain(ctx[k]) for k in CALENDAR_KEYS if k in ctx}
        data['lists'] = {k: link('settings_mappings:domain-list', domain=k)['route'] for k in ('special-days', 'special-events')}
        return Response(data)


# ---------------------------------------------------------------------------------------------------- standard, copy

class MappingStandardView(MappingsAPIView):
    def _view(self, request):
        from apps.settings.mappings.views.standard import StandardMappingView
        self.require_manage(request)
        view = StandardMappingView()
        view.setup(request._request)
        return view

    def _form(self, view, data=None):
        kwargs = view.get_form_kwargs()
        kwargs.update(data=data, initial=view.get_initial())
        return view.get_form_class()(**kwargs)

    def _payload(self, request, form):
        from apps.properties.core.scope import get_scope
        return {'scope': _scope_json(get_scope(request._request)), 'form': form_json(form)}

    def get(self, request):
        view = self._view(request)
        return Response(self._payload(request, self._form(view)))

    def post(self, request):
        view = self._view(request)
        form = self._form(view, form_data({k: x for k, x in request.data.items() if k != 'action'}))
        if not form.is_valid():
            return Response(self._payload(request, form), status=http.HTTP_400_BAD_REQUEST)
        template = form.cleaned_data.get('template')
        if request.data.get('action') == 'apply':
            level, message = view.start_apply(template, form.cleaned_data.get('remember'))
            return Response({'level': level, 'message': message})
        p = view.preview(template)
        return Response({'preview': {
            'template': template.name if template else None, 'more': p['preview_more'], 'total': p['preview_total'],
            'rows': [{'name': r['property'].name, 'resort': r['property'].resort or '', 'lines': [x.summary() for x in r['results']]}
                     for r in p['preview']],
        }})


class MappingCopyView(MappingsAPIView):
    def _view(self, request):
        from apps.settings.mappings.views.bulk_copy import BulkMappingCopyView
        self.require_manage(request)
        view = BulkMappingCopyView()
        view.setup(request._request)
        return view

    def _form(self, view, data=None):
        kwargs = view.get_form_kwargs()
        kwargs.update(data=data)
        return view.get_form_class()(**kwargs)

    def get(self, request):
        return Response({'form': form_json(self._form(self._view(request)))})

    def post(self, request):
        view = self._view(request)
        form = self._form(view, form_data(request.data))
        if not form.is_valid():
            return Response({'form': form_json(form)}, status=http.HTTP_400_BAD_REQUEST)
        return Response({'message': view.run(form), 'next': '/mappings'})
