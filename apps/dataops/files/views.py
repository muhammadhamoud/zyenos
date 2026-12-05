import datetime as dt

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.urls import reverse
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from apps.core.common.access import (
    can_download_files, can_manage_mappings, can_view_dataops, deny_access, get_accessible_properties, user_is_site_owner,
)
from apps.core.common.http import parse_int
from apps.dataops.files import monitor
from apps.dataops.files.events import safe_sync
from apps.dataops.files.inbox import expected_name, request_reload, resolve_request, save_upload, visible_requests
from apps.properties.core.scope import get_scope
from apps.core.common.mixins import BreadcrumbMixin
from apps.core.security.services import log_security_event
from apps.dataops.files.forms import FileFilterForm
from apps.dataops.files.models import FileDownloadHistory, FileRecord, FileUpload, ReloadRequest
from apps.dataops.files.selectors import accessible_download_history, accessible_file_records
from apps.dataops.files.services import export_file_records_csv


class DataOpsAccessMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not can_view_dataops(request.user):
            return deny_access(request, 'You do not have permission to view data operations.')
        return super().dispatch(request, *args, **kwargs)


class DataOpsDashboardView(DataOpsAccessMixin, BreadcrumbMixin, TemplateView):
    """
    Data Management: for every property in the working scope, which daily file arrived and loaded,
    day by day, which days are missing and why, plus what needs attention, files sent from the portal
    and open reload requests.
    """

    template_name = 'dataops/dashboard.html'
    WINDOWS = (7, 14, 30)

    def get_context_data(self, **kwargs):
        safe_sync()  # close requests / mark uploads the loader has loaded since the last visit
        context = super().get_context_data(**kwargs)
        days = parse_int(self.request.GET.get('days')) or 14
        days = days if days in self.WINDOWS else 14
        scope = get_scope(self.request)
        properties = list(scope.properties) if scope else []
        result = monitor.build(properties, days=days)
        ids = [p.id for p in properties]
        context.update(result)
        context.update(
            scope=scope, days=days, windows=self.WINDOWS,
            attention=[r for r in result['rows'] if r['attention']],
            open_requests=ReloadRequest.objects.filter(property_id__in=ids, status=ReloadRequest.Status.OPEN)
            .select_related('property', 'requested_by').order_by('business_date')[:20],
            recent_uploads=FileUpload.objects.filter(property_id__in=ids).select_related('property', 'uploaded_by')[:8],
            can_send=can_manage_mappings(self.request.user),
            is_site_team=user_is_site_owner(self.request.user),
            cover_days=settings.ROI_COVER_DAYS, due_hour=settings.ROI_FILE_DUE_HOUR,
            statuses=[(k, *v) for k, v in monitor.STATUSES.items() if k != 'none'],
            breadcrumbs=[('Dashboard', reverse('analytics:metrics')), ('Data Management', '')],
            dm_tab='dashboard', dm_open_count=visible_requests(self.request.user).filter(status=ReloadRequest.Status.OPEN).count(),
        )
        cells = {(c.property.id, c.date): c for row in result['rows'] for c in row['days']}
        uploads = list(context['recent_uploads'])
        for u in uploads:  # status of each sent file, from the grid
            u.cell = cells.get((u.property_id, u.business_date))
        context['recent_uploads'] = uploads
        return context


class DayView(DataOpsAccessMixin, BreadcrumbMixin, TemplateView):
    """One property's day: its file, each part's load status, and what to do about it."""

    template_name = 'dataops/day.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.property_obj = get_object_or_404(get_accessible_properties(request.user), pk=kwargs['pk'])
            try:
                self.business_date = dt.date.fromisoformat(kwargs['date'])
            except ValueError:
                raise Http404('Not a date.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        safe_sync()
        context = super().get_context_data(**kwargs)
        prop, day = self.property_obj, self.business_date
        context.update(
            property=prop, cell=monitor.day(prop, day),
            uploads=FileUpload.objects.filter(property=prop, business_date=day).select_related('uploaded_by'),
            requests=ReloadRequest.objects.filter(property=prop, business_date=day).select_related('requested_by', 'resolved_by'),
            expected_name=expected_name(prop, day),
            can_send=can_manage_mappings(self.request.user),
            is_site_team=user_is_site_owner(self.request.user),
            prev_day=day - dt.timedelta(days=1),
            next_day=day + dt.timedelta(days=1) if day + dt.timedelta(days=1) < timezone.localdate() else None,
            breadcrumbs=[('Dashboard', reverse('analytics:metrics')), ('Data Management', reverse('dataops:dashboard')),
                         (f'{prop.name} · {day:%d %b %Y}', '')],
        )
        return context

    def post(self, request, *args, **kwargs):
        prop, day, action = self.property_obj, self.business_date, request.POST.get('action')
        here = request.path
        if action in ('upload', 'request') and not can_manage_mappings(request.user):
            return deny_access(request, 'Only an Owner or Admin can send files or ask for a reload.')
        if action == 'upload':
            upload = request.FILES.get('file')
            if not upload:
                messages.error(request, 'Choose the file to send.')
                return redirect(here)
            try:
                saved = save_upload(prop, upload, request.user, request.POST.get('note', ''))
            except ValidationError as exc:
                messages.error(request, ' '.join(exc.messages))
                return redirect(here)
            messages.success(request, f'{saved.file_name} received. It loads with the next scheduled load; this page shows when.')
            return redirect(reverse('dataops:day', args=[prop.pk, saved.business_date.isoformat()]))
        if action == 'request':
            request_reload(prop, day, request.user, request.POST.get('message', '').strip())
            messages.success(request, 'Reload requested. The site team was notified; you will be told when it is done.')
            return redirect(here)
        if action in ('done', 'declined'):
            if not user_is_site_owner(request.user):
                return deny_access(request, 'Only the site team closes reload requests.')
            req = get_object_or_404(ReloadRequest, pk=parse_int(request.POST.get('request')), property=prop, status=ReloadRequest.Status.OPEN)
            resolve_request(req, request.user, action, request.POST.get('note', '').strip())
            messages.success(request, f'Request marked {action}.')
            return redirect(here)
        return redirect(here)


class ReloadRequestListView(DataOpsAccessMixin, BreadcrumbMixin, ListView):
    """Reload requests and files sent, for the working scope (site team: everything)."""

    template_name = 'dataops/requests.html'
    context_object_name = 'requests'
    paginate_by = 30

    def get_queryset(self):
        safe_sync()
        qs = visible_requests(self.request.user).order_by('-created_at')
        self.dm_open_count = qs.filter(status=ReloadRequest.Status.OPEN).count()
        self.status = self.request.GET.get('status', 'open')
        if self.status in ReloadRequest.Status.values:
            qs = qs.filter(status=self.status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            status=self.status, statuses=ReloadRequest.Status.choices, dm_tab='requests', dm_open_count=self.dm_open_count,
            breadcrumbs=[('Dashboard', reverse('analytics:metrics')), ('Data Management', reverse('dataops:dashboard')), ('Reload requests', '')],
        )
        return context


class BaseFileListView(DataOpsAccessMixin, BreadcrumbMixin, ListView):
    template_name = 'dataops/file_list.html'
    context_object_name = 'files'
    paginate_by = 25
    page_title = 'Files'
    force_status = None

    def get_filter_form(self):
        return FileFilterForm(self.request.GET or None, user=self.request.user)

    def get_queryset(self):
        queryset = accessible_file_records(self.request.user)
        self.filter_form = self.get_filter_form()
        if self.filter_form.is_valid():
            cleaned = self.filter_form.cleaned_data
            if cleaned.get('q'):
                queryset = queryset.filter(file_name__icontains=cleaned['q'])
            if cleaned.get('property'):
                queryset = queryset.filter(property=cleaned['property'])
            if cleaned.get('source_system'):
                queryset = queryset.filter(source_system=cleaned['source_system'])
            if cleaned.get('file_type'):
                queryset = queryset.filter(file_type__icontains=cleaned['file_type'])
            if cleaned.get('status'):
                queryset = queryset.filter(status=cleaned['status'])
            if cleaned.get('start_date'):
                queryset = queryset.filter(expected_for_date__gte=cleaned['start_date'])
            if cleaned.get('end_date'):
                queryset = queryset.filter(expected_for_date__lte=cleaned['end_date'])
        if self.force_status:
            queryset = queryset.filter(status=self.force_status)
        return queryset.order_by('-created_at')

    def get(self, request, *args, **kwargs):
        if request.GET.get('export') == 'csv':
            return export_file_records_csv(self.get_queryset())  # all filtered rows, not one page
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = getattr(self, 'filter_form', self.get_filter_form())
        context['page_title'] = self.page_title
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('DataOps', reverse('dataops:dashboard')), (self.page_title, '')]
        return context


class FileListView(BaseFileListView):
    page_title = 'All files'


class MissingFilesView(BaseFileListView):
    page_title = 'Missing files'
    force_status = FileRecord.LifecycleStatus.MISSING


class LoadedFilesView(BaseFileListView):
    page_title = 'Loaded files'
    force_status = FileRecord.LifecycleStatus.LOADED


class DownloadedFilesView(DataOpsAccessMixin, BreadcrumbMixin, ListView):
    template_name = 'dataops/download_history_list.html'
    context_object_name = 'download_events'
    paginate_by = 25

    def get_queryset(self):
        return accessible_download_history(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Downloaded files'
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('DataOps', reverse('dataops:dashboard')), ('Downloaded files', '')]
        return context


class FileDetailView(DataOpsAccessMixin, BreadcrumbMixin, DetailView):
    template_name = 'dataops/file_detail.html'
    context_object_name = 'file_record'

    def get_queryset(self):
        return accessible_file_records(self.request.user).prefetch_related('event_logs', 'download_history', 'ingestion_jobs')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('DataOps', reverse('dataops:dashboard')), ('Files', reverse('dataops:file-list')), (self.object.file_name, '')]
        context['can_download'] = can_download_files(self.request.user)
        return context


class FileDownloadView(DataOpsAccessMixin, View):
    def get(self, request, *args, **kwargs):
        if not can_download_files(request.user):
            return deny_access(request, 'You do not have permission to download files.')
        file_record = get_object_or_404(accessible_file_records(request.user), pk=kwargs['pk'])
        FileDownloadHistory.objects.create(
            file_record=file_record,
            user=request.user,
            property=file_record.property,
            reason='Manual review download',
            source_workflow='dashboard',
            ip_address=request.META.get('REMOTE_ADDR'),
        )
        log_security_event(
            category='dataops',
            event_type='file_downloaded',
            severity='info',
            user=request.user,
            property_obj=file_record.property,
            object_repr=file_record.file_name,
            details={'file_id': file_record.id},
            ip_address=request.META.get('REMOTE_ADDR'),
        )
        content = '\n'.join([
            f'File: {file_record.file_name}',
            f'Property: {file_record.property.name}',
            f'Source system: {file_record.source_system.name}',
            f'Status: {file_record.status}',
            f'Expected date: {file_record.expected_for_date}',
            f'Notes: {file_record.notes}',
        ])
        response = HttpResponse(content, content_type='text/plain')
        response['Content-Disposition'] = f'attachment; filename="{file_record.file_name}.txt"'
        return response
