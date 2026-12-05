from django.contrib import admin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html

from apps.core.siteinfo.models import SiteInformation
from apps.core.siteinfo.services import get_site_info


@admin.register(SiteInformation)
class SiteInformationAdmin(admin.ModelAdmin):
    """One record: the list opens it (or the empty form when there is none yet). It cannot be deleted;
    empty fields use the defaults."""

    readonly_fields = ('preview', 'updated_at')
    fieldsets = (
        ('Site', {
            'fields': ('preview', 'site_name', 'slogan', 'company_name', 'logo', 'logo_dark', 'favicon'),
            'description': 'Empty fields use the defaults. Texts may use {company}, {site_name} and {year}.',
        }),
        ('Sign-in page', {'fields': ('sign_in_title', 'sign_in_text', 'support_email')}),
        ('Footer of the sign-in and account pages', {
            'fields': ('security_notice', 'legal_notice', 'monitoring_notice', 'copyright_start_year', 'copyright_text'),
        }),
        ('Terms of Use and Privacy Policy (links on the right of the copyright)', {
            'fields': ('terms_url', 'terms_text', 'privacy_url', 'privacy_text'),
            'description': 'Each link goes to your own page when its link is set, else to the built-in page showing its text.',
        }),
        (None, {'fields': ('updated_at',)}),
    )

    @admin.display(description='Now showing')
    def preview(self, obj):
        info = get_site_info()
        return format_html('<strong>{}</strong> · {} · {}<br><a href="{}" target="_blank" rel="noopener">Open the sign-in page</a>'
                           ' (in a private window to see it signed out)',
                           info.site_name, info.slogan or '(no subtitle)', info.copyright_line, reverse('login'))

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not SiteInformation.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = SiteInformation.objects.first()
        if obj:
            return redirect(reverse('admin:siteinfo_siteinformation_change', args=[obj.pk]))
        return redirect(reverse('admin:siteinfo_siteinformation_add'))
