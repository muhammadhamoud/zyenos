from django.contrib import admin

from .models import PageView, SignIn


@admin.register(PageView)
class PageViewAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'path', 'view_name', 'duration_ms')
    list_filter = ('view_name',)
    search_fields = ('user__email', 'path')
    raw_id_fields = ('user',)


@admin.register(SignIn)
class SignInAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'username', 'user', 'success', 'ip_address')
    list_filter = ('success',)
    search_fields = ('username', 'user__email', 'ip_address')
    raw_id_fields = ('user',)
