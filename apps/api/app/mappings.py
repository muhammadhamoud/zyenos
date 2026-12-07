"""
Mappings for the Angular app (the Django pages settings_mappings:overview and :audit). Same figures as
apps/settings/mappings/views/common.py (mapping_overview_metrics for the working scope) and the same services for
the actions (opera_sync.start_sync, workbook.start_import). Viewing needs can_view_mappings, changing
can_manage_mappings. The code lists are in mapping_lists.py, the forms, code pages, hierarchy, copy, standard
mappings and calendar in mapping_forms.py.

    GET  /api/app/mappings/                   overview: totals, one card per mapping type, exchange rates, Excel choices
    GET  /api/app/mappings/audit/             coverage per property and mapping type
    POST /api/app/mappings/sync/              {"domain": key or ""}: pull new codes from Opera (background job)
    POST /api/app/mappings/import/            multipart file, check_only, next: queue an Excel import (background job)
    GET  /api/app/mappings/import/status/     running imports, and the last result (once)
"""

from django.db.models import Count, Max
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.api.app.navigation import link
from apps.api.app.views import AppAPIView
from apps.core.common.access import can_manage_mappings, can_view_mappings
from apps.properties.core.scope import get_scope
from apps.settings.mappings.selectors.common import mapping_overview_metrics
from apps.settings.mappings.services.workbook import export_choice


class MappingsAPIView(AppAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not can_view_mappings(request.user):
            raise PermissionDenied('You do not have access to mappings.')

    def require_manage(self, request):
        if not can_manage_mappings(request.user):
            raise PermissionDenied('You can view mappings, but only an Owner or Admin can change them.')


def _scope_json(scope) -> dict:
    return {'label': scope.label if scope else '', 'count': len(scope.properties) if scope else 0}


def _import_status(user) -> dict:
    from apps.settings.mappings.services import workbook
    return {'running': workbook.running_imports(user), 'result': workbook.latest_result(user)}


class MappingsOverviewView(MappingsAPIView):
    def get(self, request):
        from apps.planning.exchange.services import currency_usage, tables_for_scope
        from apps.settings.mappings.services import guides
        from apps.properties.core.selectors import get_accessible_properties
        from apps.properties.core.setup_workbook import domain_choices
        user = request.user
        scope = get_scope(request._request)
        m = mapping_overview_metrics(user, scope.property_ids if scope else [])
        rates = tables_for_scope(user, scope).aggregate(count=Count('id'), latest=Max('as_of'))
        domains = [{
            'key': d['key'], 'label': d['label'], 'description': d['description'], 'icon': d['icon'],
            'bar': d['top_bar_class'], 'progress_bar': d['progress_bar_class'], 'icon_bg': d['icon_bg_class'], 'icon_text': d['icon_text_class'],
            'source': d['source_label'].replace('PMS ', '').capitalize(), 'last_synced': d['last_synced'],
            'total': d['total'], 'mapped': d['mapped'], 'unmapped': d['unmapped'], 'review': d['review'], 'pct': d['pct'],
            'syncable': d['syncable'], 'guide': d['guide'],
            'list': link(d['list_url_name'], domain=d['slug']),
            'hierarchy': link('settings_mappings:domain-hierarchy-tree', domain=d['slug']),
        } for d in m['domains']]
        manage = can_manage_mappings(user)
        return Response({
            'scope': _scope_json(scope),
            'totals': {k: m[f'total_{k}'] for k in ('mapped', 'unmapped', 'review', 'inactive')},
            'domains': domains,
            'exchange': {**rates, 'currencies': len(currency_usage(scope.properties)) if scope else 0},
            'guides': {'exchange': guides.EXCHANGE_GUIDE, 'copy': guides.COPY_GUIDE},   # the (?) on the two other cards
            'excel_export': export_choice(request._request),
            'excel_domains': [{'key': k, 'label': label, 'default': on} for k, label, on in domain_choices()],
            'can_manage': manage,
            'multiple_properties': get_accessible_properties(user).count() > 1,
            'links': {
                'standard': link('settings_mappings:standard'),
                'bulk_copy': link('settings_mappings:mapping_bulk_copy'),
                'export': reverse('settings_mappings:excel-export'),
            },
            'import': _import_status(user),
        })


class MappingsAuditView(MappingsAPIView):
    def get(self, request):
        scope = get_scope(request._request)
        m = mapping_overview_metrics(request.user, scope.property_ids if scope else [])
        coverage, domains = m['coverage_by_property'], m['domains']
        rows = []
        for prop in (scope.properties if scope else []):
            cells, total, unmapped = [], 0, 0
            for d in domains:
                cell = coverage.get(prop.id, {}).get(d['key'])
                if cell and cell['total']:
                    total += cell['total']
                    unmapped += cell['unmapped']
                    lk = link(d['list_url_name'], domain=d['slug'])
                    query = f'?property={prop.id}&unmapped=on'
                    cell = {'total': cell['total'], 'unmapped': cell['unmapped'], 'pct': cell['pct'],
                            'route': lk['route'] + query if lk['route'] else None, 'href': lk['href'] + query if lk['href'] else None}
                else:
                    cell = None
                cells.append(cell)
            rows.append({'id': prop.id, 'name': prop.name, 'resort': prop.resort or '', 'cells': cells, 'total': total,
                         'unmapped': unmapped, 'pct': round(100 * (total - unmapped) / total) if total else None})
        return Response({'scope': _scope_json(scope), 'domains': [{'key': d['key'], 'label': d['label']} for d in domains],
                         'rows': rows, 'total_codes': m['total_mapped'] + m['total_unmapped'], 'total_unmapped': m['total_unmapped']})


class MappingsSyncView(MappingsAPIView):
    def post(self, request):
        from apps.settings.mappings.services.opera_sync import start_sync, syncable_domains
        self.require_manage(request)
        key = request.data.get('domain') or None
        if key and key not in syncable_domains():
            raise ValidationError({'domain': ['Unknown mapping type.']})
        level, message = start_sync(request.user, get_scope(request._request), key)
        return Response({'level': level, 'message': message})


class MappingsImportView(MappingsAPIView):
    def post(self, request):
        from apps.settings.mappings.services import workbook
        self.require_manage(request)
        check_only = str(request.data.get('check_only', '')).lower() in ('1', 'true', 'on')
        back = str(request.data.get('next') or '')   # the page the import was started from (a mapping list)
        back = back if back.startswith('/app/mappings') and '//' not in back else '/app/mappings'
        level, message = workbook.start_import(request.user, request.FILES.get('file'), check_only, back)
        return Response({'level': level, 'message': message, **_import_status(request.user)},
                        status=200 if level != 'error' else 400)


class MappingsImportStatusView(MappingsAPIView):
    def get(self, request):
        return Response(_import_status(request.user))
