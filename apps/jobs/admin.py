from django.contrib import admin

from .models import BackgroundJob


@admin.register(BackgroundJob)
class BackgroundJobAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'status', 'progress_done', 'progress_total', 'created_by', 'created_at', 'finished_at')
    list_filter = ('status', 'kind')
    search_fields = ('title', 'message')
    readonly_fields = [f.name for f in BackgroundJob._meta.fields]
