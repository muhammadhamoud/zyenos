"""
Import properties from Excel (site owner only): replaces the `import_properties` command.
The service is apps/properties/core/import_workbook.py.

    GET  /api/app/properties/import/                        organizations (with their attribute count), links
    GET  /api/app/properties/import/template/?organization=<id>&existing=1    the template (.xlsx)
    POST /api/app/properties/import/   multipart: file (.xlsx or .csv), organization (needed for .csv),
                                       action=check|load, mappings=on   -> the report (400 when it has errors)
"""

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status as http
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.api.app.navigation import link
from apps.api.app.views import AppAPIView
from apps.core.common.access import user_is_site_owner
from apps.properties.core.models import Organization

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MAX_UPLOAD = 20 * 1024 * 1024


def _site_owner(request):
    if not user_is_site_owner(request.user):
        raise PermissionDenied('Only the site owner imports properties.')


def _organization(value):
    try:
        return Organization.objects.filter(pk=int(value)).first()
    except (TypeError, ValueError):
        return None


def _report(r):
    return {'errors': r.errors[:150], 'error_count': r.error_count, 'lines': r.lines, 'saved': r.saved,
            'created': r.created, 'updated': r.updated, 'unchanged': r.unchanged}


class PropertyImportView(AppAPIView):
    def get(self, request):
        _site_owner(request)
        from apps.settings.mappings.services.standard_org import standard_codes
        std = standard_codes()[0]
        orgs = (Organization.objects.filter(is_active=True).exclude(code=std)
                .annotate(n_attributes=Count('property_attributes', filter=Q(property_attributes__is_active=True), distinct=True),
                          n_properties=Count('properties', distinct=True))
                .order_by('name'))
        return Response({
            'organizations': [{'id': o.pk, 'code': o.code, 'name': o.name, 'attributes': o.n_attributes,
                               'properties': o.n_properties} for o in orgs],
            'links': {'back': link('properties:property-create'), 'attributes': link('properties:attribute-list'),
                      'setup': link('properties:property-setup')},
        })

    def post(self, request):
        _site_owner(request)
        from apps.properties.core.import_workbook import load_import_file
        from apps.properties.core.setup_workbook import SetupError
        action = request.data.get('action')
        if action not in ('check', 'load'):
            return Response({'failure': 'Choose check or load.'}, status=http.HTTP_400_BAD_REQUEST)
        file = request.FILES.get('file')
        if file is None:
            return Response({'failure': 'Choose the filled template (.xlsx or .csv) first.'}, status=http.HTTP_400_BAD_REQUEST)
        if not file.name.lower().endswith(('.xlsx', '.csv')):
            return Response({'failure': 'The file must be the Excel template (.xlsx) or a .csv with its headers.'},
                            status=http.HTTP_400_BAD_REQUEST)
        if file.size > MAX_UPLOAD:
            return Response({'failure': 'The file is larger than 20 MB.'}, status=http.HTTP_400_BAD_REQUEST)
        org = _organization(request.data.get('organization'))
        try:
            report = load_import_file(file, request.user, organization=org, check_only=action == 'check',
                                      set_up_mappings=request.data.get('mappings') in ('on', 'true', '1'))
        except SetupError as exc:
            return Response({'failure': str(exc)}, status=http.HTTP_400_BAD_REQUEST)
        failed = bool(report.errors)
        return Response({'report': _report(report), 'checked': action == 'check', 'failure': ''},
                        status=http.HTTP_400_BAD_REQUEST if failed else http.HTTP_200_OK)


class PropertyImportTemplateView(AppAPIView):
    def get(self, request):
        _site_owner(request)
        from apps.properties.core.import_workbook import build_template
        org = _organization(request.query_params.get('organization'))
        if org is None:
            return Response({'detail': 'Choose the organization.'}, status=http.HTTP_400_BAD_REQUEST)
        data = build_template(org, include_existing=request.query_params.get('existing') in ('1', 'true', 'on'),
                              user=request.user)
        name = f'property_import_{slugify(org.code)}_{timezone.localdate():%Y%m%d}.xlsx'
        resp = HttpResponse(data, content_type=XLSX)
        resp['Content-Disposition'] = f'attachment; filename="{name}"'
        return resp
