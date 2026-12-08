"""
Site owner only: the Power BI report catalog and who subscribes to it (account menu: *Reports & groups*,
*Subscriptions*). Rules for subscriptions: apps/powerbi/embedded/subscriptions.py.

    GET    /api/app/report-admin/                    report groups with their reports, and the choices of the forms
    POST   /api/app/report-admin/groups/             new group;    POST/DELETE .../groups/<pk>/   save / delete
    POST   /api/app/report-admin/reports/            new report;   POST/DELETE .../reports/<pk>/  save / delete
    GET    /api/app/report-admin/ids/workbook/       the Power BI ids sheet (.xlsx): one row per report, by slug
    POST   /api/app/report-admin/ids/                multipart: file (.xlsx or .csv), action=check|load, overwrite=on
                                                     -> the report (400 when it has errors); rules: ids_workbook.py
    GET    /api/app/subscriptions/                   ?organization=<id>&q=&page=: groups (columns), the organization's
                                                     subscriptions and its properties with theirs
    POST   /api/app/subscriptions/property/          {"property", "group", "on"}
    POST   /api/app/subscriptions/organization/      {"organization", "group", "on"}
    POST   /api/app/subscriptions/property-all/      {"property", "mode": "all" | "none" | "default"}
"""

from __future__ import annotations

from django import forms
from django.contrib.auth.models import Group as Role
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView
from apps.core.common.access import user_is_site_owner
from apps.powerbi.embedded import subscriptions
from apps.powerbi.embedded.models import (OrganizationReportGroupSubscription, PowerBIReport,
                                          PropertyReportGroupSubscription, ReportGroup)

COLORS = ['sky', 'blue', 'indigo', 'violet', 'purple', 'fuchsia', 'pink', 'rose', 'red', 'orange', 'amber', 'yellow',
          'lime', 'green', 'emerald', 'teal', 'cyan', 'slate']


class SiteOwnerView(AppAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not user_is_site_owner(request.user):
            raise PermissionDenied('Only the site owner manages reports and subscriptions.')


# ---------------------------------------------------------------------------------------------- catalog
class GroupForm(forms.ModelForm):
    class Meta:
        model = ReportGroup
        fields = ['name', 'slug', 'description', 'icon', 'color', 'sort_order', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False   # built from the name when left empty
        self.fields['sort_order'].required = False

    def clean_sort_order(self):
        return self.cleaned_data.get('sort_order') or 0

    def clean_slug(self):
        slug = slugify(self.cleaned_data.get('slug') or self.cleaned_data.get('name') or '')
        if not slug:
            raise forms.ValidationError('Give the group a name.')
        if ReportGroup.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another group already uses this slug.')
        return slug

    def clean_icon(self):
        icon = (self.cleaned_data.get('icon') or '').strip().replace('fas ', '')
        return icon or 'fa-folder'


class ReportForm(forms.ModelForm):
    embed_url = forms.URLField(required=False)

    class Meta:
        model = PowerBIReport
        fields = ['report_group', 'name', 'slug', 'description', 'powerbi_report_id', 'workspace_id', 'dataset_id',
                  'embed_url', 'allowed_roles', 'sort_order', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False   # built from the name when left empty
        self.fields['sort_order'].required = False
        self.fields['powerbi_report_id'].required = False   # the catalog comes first, the Power BI setup later
        self.fields['workspace_id'].required = False

    def clean_sort_order(self):
        return self.cleaned_data.get('sort_order') or 0

    def clean_slug(self):
        slug = slugify(self.cleaned_data.get('slug') or self.cleaned_data.get('name') or '')
        if not slug:
            raise forms.ValidationError('Give the report a name.')
        if PowerBIReport.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another report already uses this slug.')
        return slug

    def clean(self):
        data = super().clean()
        rid, wid = (data.get('powerbi_report_id') or '').strip(), (data.get('workspace_id') or '').strip()
        if rid and wid and not data.get('embed_url'):   # the standard embed address (as manage.py add_report)
            data['embed_url'] = f'https://app.powerbi.com/reportEmbed?reportId={rid}&groupId={wid}'
        return data


def _errors(form) -> Response:
    return Response({'errors': {k: [str(e) for e in v] for k, v in form.errors.items()}}, status=400)


def _group(g, reports) -> dict:
    return {'id': g.pk, 'name': g.name, 'slug': g.slug, 'description': g.description, 'icon': g.icon or 'fa-folder',
            'color': (g.color or 'sky').strip(), 'sort_order': g.sort_order, 'is_active': g.is_active,
            'properties': g.n_props, 'organizations': g.n_orgs,
            'reports': [{'id': r.pk, 'group': r.report_group_id, 'name': r.name, 'slug': r.slug,
                         'description': r.description, 'powerbi_report_id': r.powerbi_report_id,
                         'workspace_id': r.workspace_id, 'dataset_id': r.dataset_id, 'embed_url': r.embed_url,
                         'allowed_roles': r.allowed_roles, 'sort_order': r.sort_order, 'is_active': r.is_active}
                        for r in reports.get(g.pk, [])]}


class ReportAdminView(SiteOwnerView):
    def get(self, request):
        groups = ReportGroup.objects.annotate(
            n_props=Count('property_subscriptions', filter=Q(property_subscriptions__is_active=True), distinct=True),
            n_orgs=Count('organization_subscriptions', filter=Q(organization_subscriptions__is_active=True), distinct=True),
        ).order_by('sort_order', 'name')
        reports = {}
        for r in PowerBIReport.objects.order_by('sort_order', 'name'):
            reports.setdefault(r.report_group_id, []).append(r)
        return Response({
            'groups': [_group(g, reports) for g in groups],
            'colors': COLORS,
            'roles': list(Role.objects.order_by('name').values_list('name', flat=True)),
        })


class GroupSaveView(SiteOwnerView):
    def post(self, request, pk=None):
        group = get_object_or_404(ReportGroup, pk=pk) if pk else None
        form = GroupForm(request.data, instance=group)
        if not form.is_valid():
            return _errors(form)
        g = form.save()
        return Response({'id': g.pk, 'message': f'Report group "{g.name}" saved.'})

    def delete(self, request, pk):
        g = get_object_or_404(ReportGroup, pk=pk)
        n = g.reports.count()
        g.delete()
        return Response({'message': f'Report group "{g.name}" deleted' + (f' with its {n} report{"s" if n != 1 else ""}.' if n else '.')})


class ReportSaveView(SiteOwnerView):
    def post(self, request, pk=None):
        report = get_object_or_404(PowerBIReport, pk=pk) if pk else None
        form = ReportForm(request.data, instance=report)
        if not form.is_valid():
            return _errors(form)
        r = form.save(commit=False)
        if report is None:
            r.created_by = request.user
        r.updated_by = request.user
        r.save()
        return Response({'id': r.pk, 'message': f'Report "{r.name}" saved.'})

    def delete(self, request, pk):
        r = get_object_or_404(PowerBIReport, pk=pk)
        r.delete()
        return Response({'message': f'Report "{r.name}" deleted.'})


# ---------------------------------------------------------------------------------------------- Power BI ids from Excel
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MAX_UPLOAD = 5 * 1024 * 1024


class ReportIdsWorkbookView(SiteOwnerView):
    def get(self, request):
        from django.http import HttpResponse
        from django.utils import timezone
        from apps.powerbi.embedded.ids_workbook import build_workbook
        resp = HttpResponse(build_workbook(request.user), content_type=XLSX)
        resp['Content-Disposition'] = f'attachment; filename="powerbi_report_ids_{timezone.localdate():%Y%m%d}.xlsx"'
        return resp


class ReportIdsImportView(SiteOwnerView):
    def post(self, request):
        from apps.powerbi.embedded.ids_workbook import IdsFileError, load_ids_file
        action = request.data.get('action')
        if action not in ('check', 'load'):
            return Response({'failure': 'Choose check or load.'}, status=400)
        file = request.FILES.get('file')
        if file is None:
            return Response({'failure': 'Choose the filled sheet (.xlsx or .csv) first.'}, status=400)
        if not file.name.lower().endswith(('.xlsx', '.csv')):
            return Response({'failure': 'The file must be the downloaded sheet (.xlsx) or a .csv with its headers.'}, status=400)
        if file.size > MAX_UPLOAD:
            return Response({'failure': 'The file is larger than 5 MB.'}, status=400)
        try:
            rep = load_ids_file(file, request.user, check_only=action == 'check',
                                overwrite=request.data.get('overwrite') in ('on', 'true', '1'))
        except IdsFileError as exc:
            return Response({'failure': str(exc)}, status=400)
        body = {'checked': action == 'check', 'failure': '', 'report': {
            'errors': rep.errors[:150], 'error_count': len(rep.errors), 'warnings': rep.warnings[:150],
            'lines': rep.lines, 'kept': rep.kept, 'updated': rep.updated, 'unchanged': rep.unchanged, 'saved': rep.saved}}
        return Response(body, status=400 if rep.errors else 200)


# ---------------------------------------------------------------------------------------------- subscriptions
class SubscriptionsView(SiteOwnerView):
    PER_PAGE = 50

    def get(self, request):
        from apps.properties.core.models import Organization, Property
        groups = list(ReportGroup.objects.order_by('sort_order', 'name'))
        orgs = list(Organization.objects.annotate(n=Count('properties')).order_by('name'))
        org = None
        if request.GET.get('organization'):
            org = next((o for o in orgs if str(o.pk) == request.GET['organization']), None)
        elif orgs:
            org = orgs[0]
        q = (request.GET.get('q') or '').strip()
        props = Property.objects.filter(organization=org) if org else Property.objects.none()
        if q:
            props = props.filter(Q(name__icontains=q) | Q(resort__icontains=q) | Q(code__icontains=q))
        items, page = page_of(props.order_by('name'), request, self.PER_PAGE)
        state = {}
        for pid, gid, active in PropertyReportGroupSubscription.objects.filter(
                property__in=[p.pk for p in items]).values_list('property_id', 'report_group_id', 'is_active'):
            state.setdefault(pid, {})[gid] = active
        org_on = set(OrganizationReportGroupSubscription.objects.filter(organization=org, is_active=True)
                     .values_list('report_group_id', flat=True)) if org else set()
        totals = {}
        if org:   # per group: properties of the organization with access, for the column heads
            for gid, n in (PropertyReportGroupSubscription.objects.filter(property__organization=org, is_active=True)
                           .values_list('report_group_id').annotate(n=Count('id'))):
                totals[gid] = n
        return Response({
            'groups': [{'id': g.pk, 'name': g.name, 'icon': g.icon or 'fa-folder', 'color': (g.color or 'sky').strip(),
                        'is_active': g.is_active, 'reports': g.reports.filter(is_active=True).count(),
                        'org_on': g.pk in org_on, 'org_count': totals.get(g.pk, 0)} for g in groups],
            'organizations': [{'id': o.pk, 'name': o.name, 'properties': o.n} for o in orgs],
            'organization': {'id': org.pk, 'name': org.name, 'properties': org.n} if org else None,
            'q': q,
            'properties': [{'id': p.pk, 'name': p.name, 'resort': p.resort or '', 'is_active': p.is_active,
                            'on': [g for g, a in state.get(p.pk, {}).items() if a],
                            'left_out': [g for g, a in state.get(p.pk, {}).items() if not a and g in org_on]}
                           for p in items],
            'page': page,
        })


class PropertySubscriptionView(SiteOwnerView):
    def post(self, request):
        from apps.properties.core.models import Property
        prop = get_object_or_404(Property, pk=request.data.get('property'))
        group = get_object_or_404(ReportGroup, pk=request.data.get('group'))
        on = bool(request.data.get('on'))
        subscriptions.set_property(prop, group, on)
        return Response({'message': f'{prop.name}: {group.name} {"granted" if on else "removed"}.'})


class PropertyAllSubscriptionView(SiteOwnerView):
    """{"property", "mode": "all" | "none" | "default"}: every report group of one property at once."""
    LABELS = {'all': 'every report group', 'none': 'no report group', 'default': "its organization's subscriptions"}

    def post(self, request):
        from apps.properties.core.models import Property
        prop = get_object_or_404(Property, pk=request.data.get('property'))
        mode = str(request.data.get('mode') or '')
        if mode not in self.LABELS:
            return Response({'detail': 'Unknown choice.'}, status=400)
        r = subscriptions.set_property_all(prop, mode)
        return Response({'message': f'{prop.name}: {self.LABELS[mode]} ({r["on"]} on).', **r})


class OrganizationSubscriptionView(SiteOwnerView):
    def post(self, request):
        from apps.properties.core.models import Organization
        org = get_object_or_404(Organization, pk=request.data.get('organization'))
        group = get_object_or_404(ReportGroup, pk=request.data.get('group'))
        on = bool(request.data.get('on'))
        r = subscriptions.set_organization(org, group, on)
        if on:
            msg = f'{org.name} subscribes to {group.name}: {r["added"]} propert{"y" if r["added"] == 1 else "ies"} added'
            msg += f', {r["left_out"]} left out as before.' if r['left_out'] else '.'
        else:
            msg = f'{org.name} no longer subscribes to {group.name}: removed from {r["removed"]} propert{"y" if r["removed"] == 1 else "ies"}.'
        return Response({'message': msg, **r})
