"""
Mapping code lists for the Angular app (the Django pages settings_mappings:group-list, category-list, domain-list and
detail-list). The Django list views do the work (filters, working scope, ordering, paging, the per-property choices of
each inline cell): this module runs them and returns their result as JSON, so both front ends list the same rows.
Inline changes and bulk mapping go through the same methods as the Django pages (apply, bulk_map). The forms,
code pages and hierarchy are in mapping_forms.py.

    GET  /api/app/mappings/<domain>/<level>/?q=&property=&is_active=&review_required=&unmapped=&page=
         level: group | category | mapping | detail
    POST /api/app/mappings/<domain>/<level>/<id>/<field>/   {"value": ...}  one inline cell (Owner/Admin)
    POST /api/app/mappings/<domain>/bulk/                   {"mapping_id", "detail_ids": [..]}  (Owner/Admin)
"""

from django.urls import reverse
from django.core.paginator import InvalidPage
from django.http import Http404
from rest_framework import status as http
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from apps.api.app.mappings import MappingsAPIView
from apps.api.app.navigation import link
from apps.core.common.access import can_manage_mappings
from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY
from apps.settings.mappings.templatetags.mapping_extras import choice_label
from apps.settings.mappings.views import common as v
from apps.settings.mappings.services.workbook import export_choice

LEVELS = {
    'group': (v.DomainGroupListView, 'has_group', 'group-list', 'group-update', None),
    'category': (v.DomainCategoryListView, 'has_category', 'category-list', 'category-update', None),
    'mapping': (v.DomainMappingListView, 'has_mapping', 'domain-list', 'domain-update', 'domain-detail'),
    'detail': (v.DomainDetailListView, 'has_details', 'detail-list', 'detail-update', 'detail-detail'),
}
CREATE = {'group': 'group-create', 'category': 'category-create', 'mapping': 'domain-create', 'detail': 'detail-create'}

# (level, field) -> the Django inline view whose apply() saves it, and the domain feature it needs.
INLINE = {
    ('category', 'group'): (v.DomainCategoryInlineGroupUpdateView, lambda c, k: c.get('has_category') and c.get('has_group')),
    ('mapping', 'category'): (v.DomainMappingInlineCategoryUpdateView, lambda c, k: c.get('has_category')),
    ('detail', 'mapping'): (v.DomainDetailInlineMappingUpdateView, lambda c, k: c.get('has_details')),
    ('detail', 'origin'): (v.DomainDetailInlineOriginUpdateView, lambda c, k: k == 'rate-codes'),
    ('detail', 'name'): (v.DomainDetailInlineNameUpdateView, lambda c, k: c.get('has_details')),
    ('detail', 'commission_percent'): (v.DomainDetailInlineCommissionUpdateView, lambda c, k: k == 'rate-codes'),
}

# Rate codes take their standard codes from their market segment and origin: their list links to those lists (and
# to booking sources), so they can be remapped first. Same property filter as the rate code list.
RATE_CODE_SOURCES = (('segmentations', 'Segmentation', 'fas fa-layer-group'), ('origins', 'Origins', 'fas fa-route'),
                     ('booking-sources', 'Booking sources', 'fas fa-network-wired'))


def _commission(o):
    """The rate code's commission cell: the % (editable in the list), else what the PMS flags."""
    pct = o.commission_percent
    value = f'{pct.normalize():f}' if pct is not None else ''
    hint = 'Commissionable' if o.commissionable == 'Y' else ('Not commissionable' if o.commissionable == 'N' else '')
    return {'type': 'percent', 'field': 'commission_percent', 'value': value,
            'display': f'{value}%' if value else '', 'hint': hint}


def _related(domain, request):
    if domain != 'rate-codes':
        return []
    prop = request.GET.get('property', '')
    out = []
    for key, label, icon in RATE_CODE_SOURCES:
        target = link('settings_mappings:detail-list', domain=key)
        if not (target['route'] or target['href']):
            continue
        q = f'?property={prop}' if prop.isdigit() else ''
        out.append({'label': label, 'icon': icon, **_with_query(target, q)})
    return out


def _config(domain):
    config = MAPPING_DOMAIN_REGISTRY.get(domain)
    if not config:
        raise NotFound('Unknown mapping type.')
    return config


def _has(config, feature):
    if feature == 'has_mapping':
        return config.get('has_mapping', True) and config.get('mapping_model') is not None
    return bool(config.get(feature))


def _domain_json(domain, config, level, query):
    levels = []
    for key, label in (('group', config.get('group_label_plural') or 'Groups'), ('category', 'Categories'),
                       ('mapping', config['label'] + ('' if config.get('has_details') else 's')), ('detail', config['label'] + ' Details')):
        if _has(config, LEVELS[key][1]):
            lk = link(f'settings_mappings:{LEVELS[key][2]}', domain=domain)
            levels.append({'key': key, 'label': label, 'route': lk['route']})
    create = link(f'settings_mappings:{CREATE[level]}', domain=domain)
    q = f'?{query}' if query else ''
    return {
        'key': domain, 'label': config['label'], 'description': config.get('description', ''),
        'group_label': config.get('group_label') or 'Group', 'has_group': bool(config.get('has_group')),
        'has_category': bool(config.get('has_category')), 'two_level': bool(config.get('two_level')),
        'levels': levels,
        'create': {'route': create['route'] + q if create['route'] else None, 'href': create['href'] + q if create['href'] else None, 'label': {
            'group': f"Create {config.get('group_label') or 'Group'}", 'category': 'Create Category',
            'mapping': f"Create {config['label']}", 'detail': f"Create {config['label']} detail"}[level]},
        'hierarchy': link('settings_mappings:domain-hierarchy-tree', domain=domain),
        'calendar': {'route': '/mappings/calendar?show=' + ('days' if domain == 'special-days' else 'events'), 'href': None}
                    if domain in ('special-days', 'special-events') else None,
        # Export to Excel / Import from Excel for this mapping type (the Django view; the import is api mappings/import/).
        'export': reverse('settings_mappings:excel-export'),
    }


def _with_query(target, q):
    """A link with the list's filters, so the page it opens comes back to the same list."""
    if target['route']:
        return {'route': target['route'] + q, 'href': None}
    return {'route': None, 'href': target['href'] + q} if target['href'] else None


def _status(o):
    return bool(getattr(o, 'is_active', True))


def _rows(level, config, domain, objects, query):
    """Headers and rows for one level, the same columns as templates/settings/mappings/domain_list.html."""
    def rel(field, obj, display):
        return {'type': 'rel', 'field': field, 'id': getattr(obj, f'{field}_id', None), 'display': display}

    def text(value):
        return {'type': 'text', 'value': value if value not in (None, '') else '—'}

    q = f'?{query}' if query else ''
    edit_name, view_name = LEVELS[level][3], LEVELS[level][4]
    headers, rows = ['Property', 'Code', 'Name'], []
    if level == 'detail':
        if domain == 'rate-codes':
            headers += ['Market segment', 'Origin', 'Commission %']
        else:
            if config.get('has_category') or config.get('two_level'):
                headers.append('Category')
            headers.append(f"Standard {config['label'].lower()}")
    elif level == 'category':
        headers.append('Group')
    elif level == 'mapping':
        if config.get('has_group'):
            headers.append(config.get('group_label') or 'Group')
        if config.get('has_category'):
            headers.append('Category')
    for o in objects:
        cells = [text(o.property.name), text(o.code)]
        if level == 'detail':
            cells.append({'type': 'name', 'field': 'name', 'value': o.name or ''})
            if domain == 'rate-codes':
                cells += [rel('mapping', o, choice_label(o.mapping)), rel('origin', o, choice_label(o.origin)), _commission(o)]
            else:
                if config.get('has_category') or config.get('two_level'):
                    m = o.mapping
                    cells.append(text(getattr(getattr(m, 'group' if config.get('two_level') else 'category', None), 'name', '') if m else ''))
                cells.append(rel('mapping', o, choice_label(o.mapping)))
        else:
            cells.append(text(o.name))
            if level == 'category':
                cells.append(rel('group', o, getattr(o.group, 'name', '') or '—'))
            elif level == 'mapping':
                if config.get('has_group'):
                    g = o.category.group if config.get('has_category') and getattr(o, 'category', None) else getattr(o, 'group', None)
                    cells.append(text(getattr(g, 'name', '')))
                if config.get('has_category'):
                    cells.append(rel('category', o, getattr(o.category, 'name', '') or '—'))
        edit = link(f'settings_mappings:{edit_name}', domain=domain, pk=o.pk)
        view = link(f'settings_mappings:{view_name}', domain=domain, pk=o.pk) if view_name else None
        rows.append({'id': o.pk, 'property_id': o.property_id, 'cells': cells, 'active': _status(o),
                     'review': bool(getattr(o, 'is_review_required', False)),
                     'edit': _with_query(edit, q), 'view': _with_query(view, q) if view else None})
    return headers, rows


def _options(ctx):
    """{field: {property_id: [{id, label}]}} for the inline cells of the rows shown."""
    out = {}
    for field, key in (('group', 'group_options_by_property'), ('category', 'category_options_by_property'),
                       ('mapping', 'mapping_options_by_property'), ('origin', 'origin_options_by_property')):
        if key in ctx:
            out[field] = {str(pid): [{'id': o.pk, 'label': choice_label(o)} for o in objs] for pid, objs in ctx[key].items()}
    return out


class MappingListView(MappingsAPIView):
    def get(self, request, domain, level):
        if level not in LEVELS:
            raise NotFound('Unknown list.')
        config = _config(domain)
        cls, feature = LEVELS[level][0], LEVELS[level][1]
        if not _has(config, feature):
            raise NotFound('This mapping type has no such list.')
        django_request = request._request
        view = cls()
        view.setup(django_request, domain=domain)
        view.object_list = view.get_queryset()
        try:
            ctx = view.get_context_data()
        except InvalidPage:
            get = django_request.GET.copy()
            get['page'] = '1'
            django_request.GET = get
            ctx = view.get_context_data()
        page_obj, paginator = ctx.get('page_obj'), ctx.get('paginator')
        objects = list(page_obj.object_list) if page_obj else list(ctx.get('object_list') or [])
        query = ctx.get('persistent_query', '')
        headers, rows = _rows(level, config, domain, objects, query)
        form = ctx.get('filter_form')
        return Response({
            'domain': _domain_json(domain, config, level, query),
            'related': _related(domain, request) if level == 'detail' else [],
            'level': level,
            'filters': {k: request.GET.get(k, '') for k in ('q', 'property', 'is_active', 'review_required', 'unmapped')},
            'review_filter': level == 'detail',
            'properties': [{'id': p.pk, 'name': p.name} for p in form.fields['property'].queryset.order_by('name')] if form else [],
            'headers': headers,
            'rows': rows,
            'options': _options(ctx),
            'can_manage': can_manage_mappings(request.user),
            'excel_export': export_choice(request._request),
            'bulk': {'enabled': bool(ctx.get('bulk_mapping_enabled')), 'multi_property': bool(ctx.get('bulk_mapping_multi_property')),
                     'options': ctx.get('bulk_mapping_options') or []},
            'page': ({'page': page_obj.number, 'pages': paginator.num_pages, 'count': paginator.count,
                      'start': page_obj.start_index(), 'end': page_obj.end_index()} if page_obj else
                     {'page': 1, 'pages': 1, 'count': len(objects), 'start': 1 if objects else 0, 'end': len(objects)}),
            'export': {'href': f"{link(f'settings_mappings:{LEVELS[level][2]}', domain=domain)['href']}?{query}{'&' if query else ''}export=csv"},
        })


class MappingCellView(MappingsAPIView):
    def post(self, request, domain, level, pk, field):
        self.require_manage(request)
        config = _config(domain)
        entry = INLINE.get((level, field))
        if not entry or not entry[1](config, domain):
            raise NotFound('This value cannot be changed here.')
        view = entry[0]()
        view.setup(request._request, domain=domain, pk=pk)
        obj = view.get_object_queryset().filter(pk=pk).first()
        if obj is None:
            raise NotFound('Row not found.')
        error = view.apply(obj, request.data.get('value'))
        if error:
            raise ValidationError({'value': [error]})
        if field == 'name':
            return Response({'value': obj.name or '', 'display': obj.name or '—'})
        if field == 'commission_percent':
            cell = _commission(obj)
            return Response({'value': cell['value'], 'display': cell['display']})
        related = getattr(obj, field, None)
        display = choice_label(related) if field in ('mapping', 'origin') else (getattr(related, 'name', '') or '—')
        return Response({'id': getattr(related, 'pk', None), 'display': display, 'review': bool(getattr(obj, 'is_review_required', False))})


class MappingBulkView(MappingsAPIView):
    def post(self, request, domain):
        self.require_manage(request)
        config = _config(domain)
        if not config.get('has_details'):
            raise NotFound('Bulk mapping is not available for this mapping type.')
        view = v.DetailBulkMappingUpdateView()
        view.setup(request._request, domain=domain)
        ids = [int(x) for x in request.data.get('detail_ids') or [] if str(x).isdigit()]
        mapping_id = request.data.get('mapping_id')
        level, message = view.bulk_map(config, int(mapping_id) if str(mapping_id or '').isdigit() else None, ids)
        return Response({'level': level, 'message': message}, status=http.HTTP_400_BAD_REQUEST if level == 'error' else http.HTTP_200_OK)
