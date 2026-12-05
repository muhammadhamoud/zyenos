from django.contrib import admin

from apps.demos.models import DemoRun


@admin.register(DemoRun)
class DemoRunAdmin(admin.ModelAdmin):
    list_display = ('started_at', 'kind', 'status', 'seconds', 'message')
    list_filter = ('kind', 'status')
    readonly_fields = [f.name for f in DemoRun._meta.fields]
