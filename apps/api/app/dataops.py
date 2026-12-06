"""
Data Management for the Angular app (the Django pages dataops:dashboard, dataops:day, dataops:requests). Same
monitor (apps.dataops.files.monitor), inbox and access rules as apps/dataops/files/views.py.

    GET  /api/app/dataops/?days=7|14|30                 the scope's properties x days grid, attention, tiles
    GET  /api/app/dataops/day/<property>/<YYYY-MM-DD>/   one property's day: status, parts, uploads, requests
    POST /api/app/dataops/day/<property>/<date>/upload/  multipart: file, note (Owner / Admin)
    POST /api/app/dataops/day/<property>/<date>/request/ {"message": ""} ask the site team to reload (Owner / Admin)
    POST /api/app/dataops/day/<property>/<date>/resolve/ {"request": id, "action": "done"|"declined", "note": ""} (site team)
    GET  /api/app/dataops/requests/?status=open|done|declined|all&page=
"""

import datetime as dt

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework import status as http
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView, _counts
from apps.core.common.access import can_manage_mappings, can_view_dataops, get_accessible_properties, user_is_site_owner
from apps.dataops.files import monitor
from apps.dataops.files.events import safe_sync
from apps.dataops.files.inbox import expected_name, request_reload, resolve_request, save_upload, visible_requests
from apps.dataops.files.models import FileUpload, ReloadRequest

WINDOWS = (7, 14, 30)


def _who(u) -> str | None:
    return (u.get_full_name() or u.email) if u else None


def _cell(c, with_detail=False) -> dict:
    out = {'date': c.date, 'status': c.status, 'label': c.label, 'tone': 'warn' if c.stale else c.tone, 'icon': c.icon,
           'reason': c.reason, 'open_request': bool(c.open_request)}
    if with_detail:
        out.update(file_name=c.file_name or None, extract_ts=c.extract_ts, received_at=c.received_at, loaded_at=c.loaded_at,
                   covered_by=c.covered_by, stale=c.stale,
                   processes=[{k: p.get(k) for k in ('process', 'status', 'error', 'truncated', 'received', 'inserted', 'updated', 'deleted')}
                              for p in c.processes])
    return out


def _request(r) -> dict:
    return {'id': r.pk, 'property': {'id': r.property_id, 'name': r.property.name}, 'business_date': r.business_date,
            'status': r.status, 'status_label': r.get_status_display(), 'message': r.message,
            'requested_by': _who(r.requested_by), 'created_at': r.created_at,
            'resolved_by': _who(r.resolved_by), 'resolved_at': r.resolved_at, 'resolution_note': r.resolution_note}


class DataOpsView(AppAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not can_view_dataops(request.user):
            raise PermissionDenied('You do not have permission to view data operations.')


class DataOpsOverviewView(DataOpsView):
    def get(self, request):
        from apps.properties.core.scope import get_scope
        safe_sync()   # close requests / mark uploads the loader has loaded since the last visit
        try:
            days = int(request.GET.get('days') or 14)
        except ValueError:
            days = 14
        days = days if days in WINDOWS else 14
        scope = get_scope(request._request)
        props = list(scope.properties) if scope else []
        result = monitor.build(props, days=days)
        ids = [p.id for p in props]
        cells = {(c.property.id, c.date): c for row in result['rows'] for c in row['days']}
        uploads = FileUpload.objects.filter(property_id__in=ids).select_related('property', 'uploaded_by')[:8]
        return Response({
            'scope_label': scope.label if scope else '', 'days': days, 'windows': WINDOWS,
            'etl': result['etl'], 'is_site_team': user_is_site_owner(request.user), 'can_send': can_manage_mappings(request.user),
            'dates': result['dates'], 'latest_date': result['latest_date'], 'totals': result['totals'],
            'rows': [{'property': {'id': r['property'].pk, 'name': r['property'].name, 'resort': r['property'].resort},
                      'last_loaded': r['last_loaded'], 'days': [_cell(c) for c in r['days']],
                      'attention': [_cell(c) for c in r['attention']]} for r in result['rows']],
            'not_connected': [p.name for p in result['not_connected']],
            'open_requests': [_request(r) for r in ReloadRequest.objects.filter(property_id__in=ids, status=ReloadRequest.Status.OPEN)
                              .select_related('property', 'requested_by', 'resolved_by').order_by('business_date')[:20]],
            'recent_uploads': [{'id': u.pk, 'file_name': u.file_name, 'property_id': u.property_id, 'business_date': u.business_date,
                                'uploaded_by': _who(u.uploaded_by), 'created_at': u.created_at,
                                'cell': _cell(cells[(u.property_id, u.business_date)]) if (u.property_id, u.business_date) in cells else None}
                               for u in uploads],
            'statuses': [{'key': k, 'label': v[0], 'tone': v[1], 'icon': v[2]} for k, v in monitor.STATUSES.items() if k != 'none'],
            'cover_days': settings.ROI_COVER_DAYS, 'due_hour': settings.ROI_FILE_DUE_HOUR,
            'open_count': visible_requests(request.user).filter(status=ReloadRequest.Status.OPEN).count(),
        })


class DataOpsDayView(DataOpsView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def day_of(self, request, pk, date):
        prop = get_accessible_properties(request.user).filter(pk=pk).first()
        if prop is None:
            raise NotFound('Property not found.')
        try:
            return prop, dt.date.fromisoformat(date)
        except ValueError:
            raise NotFound('Not a date.')

    def get(self, request, pk, date):
        safe_sync()
        prop, day = self.day_of(request, pk, date)
        nxt = day + dt.timedelta(days=1)
        return Response({
            'property': {'id': prop.pk, 'name': prop.name, 'resort': prop.resort},
            'cell': _cell(monitor.day(prop, day), with_detail=True),
            'expected_name': expected_name(prop, day),
            'uploads': [{'id': u.pk, 'file_name': u.file_name, 'size_bytes': u.size_bytes, 'note': u.note,
                         'uploaded_by': _who(u.uploaded_by), 'created_at': u.created_at}
                        for u in FileUpload.objects.filter(property=prop, business_date=day).select_related('uploaded_by')],
            'requests': [_request(r) for r in ReloadRequest.objects.filter(property=prop, business_date=day)
                         .select_related('property', 'requested_by', 'resolved_by')],
            'can_send': can_manage_mappings(request.user), 'is_site_team': user_is_site_owner(request.user),
            'prev_day': day - dt.timedelta(days=1), 'next_day': nxt if nxt < timezone.localdate() else None,
        })


class DataOpsUploadView(DataOpsDayView):
    def post(self, request, pk, date):
        prop, day = self.day_of(request, pk, date)
        if not can_manage_mappings(request.user):
            raise PermissionDenied('Only an Owner or Admin can send files or ask for a reload.')
        upload = request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Choose the file to send.'}, status=http.HTTP_400_BAD_REQUEST)
        try:
            saved = save_upload(prop, upload, request.user, str(request.data.get('note') or ''))
        except ValidationError as exc:
            return Response({'detail': ' '.join(exc.messages)}, status=http.HTTP_400_BAD_REQUEST)
        return Response({'file_name': saved.file_name, 'business_date': saved.business_date}, status=http.HTTP_201_CREATED)


class DataOpsRequestView(DataOpsDayView):
    def post(self, request, pk, date):
        prop, day = self.day_of(request, pk, date)
        if not can_manage_mappings(request.user):
            raise PermissionDenied('Only an Owner or Admin can send files or ask for a reload.')
        request_reload(prop, day, request.user, str(request.data.get('message') or '').strip())
        return Response({'counts': _counts(request.user)}, status=http.HTTP_201_CREATED)


class DataOpsResolveView(DataOpsDayView):
    def post(self, request, pk, date):
        prop, day = self.day_of(request, pk, date)
        if not user_is_site_owner(request.user):
            raise PermissionDenied('Only the site team closes reload requests.')
        action = request.data.get('action')
        if action not in ('done', 'declined'):
            return Response({'detail': 'Unknown action.'}, status=http.HTTP_400_BAD_REQUEST)
        req = ReloadRequest.objects.filter(pk=request.data.get('request') or 0, property=prop, status=ReloadRequest.Status.OPEN).first()
        if req is None:
            raise NotFound('Open request not found.')
        resolve_request(req, request.user, action, str(request.data.get('note') or '').strip())
        return Response({'counts': _counts(request.user)})


class DataOpsRequestsView(DataOpsView):
    def get(self, request):
        safe_sync()
        qs = visible_requests(request.user).select_related('property', 'requested_by', 'resolved_by').order_by('-created_at')
        open_count = qs.filter(status=ReloadRequest.Status.OPEN).count()
        status = request.GET.get('status') or 'open'
        if status in ReloadRequest.Status.values:
            qs = qs.filter(status=status)
        else:
            status = 'all'
        rows, page = page_of(qs, request, 30)
        return Response({'status': status, 'statuses': [{'value': v, 'label': l} for v, l in ReloadRequest.Status.choices],
                         'open_count': open_count, 'page': page, 'items': [_request(r) for r in rows]})
