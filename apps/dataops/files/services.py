import csv

from django.db.models import Count, Q
from django.http import StreamingHttpResponse
from django.utils import timezone

from apps.core.common.http import csv_safe
from apps.dataops.files.models import FileRecord
from apps.dataops.files.selectors import accessible_event_logs, accessible_file_records


def build_dataops_dashboard(user):
    status = FileRecord.LifecycleStatus
    today = timezone.localdate()
    stats = accessible_file_records(user).aggregate(
        expected_files=Count('id', filter=Q(status__in=[status.EXPECTED, status.MISSING])),
        missing_files=Count('id', filter=Q(status=status.MISSING)),
        received_files=Count('id', filter=Q(status__in=[status.RECEIVED, status.VALIDATED, status.PROCESSING])),
        failed_files=Count('id', filter=Q(status=status.FAILED)),
        loaded_files=Count('id', filter=Q(status=status.LOADED)),
        pending_validation=Count('id', filter=Q(status=status.RECEIVED)),
        overdue_files=Count('id', filter=Q(status=status.MISSING, expected_for_date__lt=today)),
    )
    return {
        'stats': stats,
        'recent_errors': accessible_event_logs(user).filter(event_type__icontains='error').order_by('-created_at')[:8],
    }


class _Echo:
    def write(self, value):
        return value


def export_file_records_csv(queryset):
    """Stream every row of the (already filtered, unpaginated) queryset as CSV."""
    writer = csv.writer(_Echo())

    def rows():
        yield writer.writerow(['File Name', 'Property', 'Source', 'Type', 'Status', 'Expected Date', 'Received At', 'Loaded At'])
        for item in queryset.iterator(chunk_size=2000):
            yield writer.writerow([csv_safe(value) for value in (
                item.file_name, item.property.name, item.source_system.name, item.file_type,
                item.status, item.expected_for_date, item.received_at, item.loaded_at,
            )])

    response = StreamingHttpResponse(rows(), content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="file-records-export.csv"'
    return response
