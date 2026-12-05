import csv

from django.http import StreamingHttpResponse

from apps.core.common.http import csv_safe


class _Echo:
    def write(self, value):
        return value


class CsvExportMixin:
    """`?export=csv` on a list view streams every filtered row (not just the current page)."""

    export_param = 'export'

    def should_export(self):
        return self.request.GET.get(self.export_param) == 'csv'

    def get_export_filename(self):
        return 'export.csv'

    def get_export_headers(self):
        """[(column header, attribute name or callable(obj)), ...]"""
        return []

    def get_export_rows(self, queryset):
        headers = self.get_export_headers()
        for obj in queryset.iterator(chunk_size=2000) if hasattr(queryset, 'iterator') else queryset:
            row = []
            for _, accessor in headers:
                value = accessor(obj) if callable(accessor) else getattr(obj, accessor, '')
                row.append(csv_safe('' if value is None else str(value)))
            yield row

    def render_to_csv_response(self, queryset):
        writer = csv.writer(_Echo())
        header = [label for label, _ in self.get_export_headers()]

        def stream():
            yield writer.writerow(header)
            for row in self.get_export_rows(queryset):
                yield writer.writerow(row)

        response = StreamingHttpResponse(stream(), content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{self.get_export_filename()}"'
        return response
