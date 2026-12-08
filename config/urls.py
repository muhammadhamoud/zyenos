from django.apps import apps
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect
from apps.api.app import spa
from django.urls import include, path, re_path
from django.utils.functional import lazy
from django.views.static import serve as serve_media


def superuser_only_has_permission(request):
    user = request.user
    return bool(user.is_authenticated and user.is_active and user.is_superuser)


admin.site.has_permission = superuser_only_has_permission
def _site_name():
    from apps.core.siteinfo.services import get_site_info
    return get_site_info().site_name


admin.site.site_header = lazy(lambda: f'{_site_name()} Administration', str)()
admin.site.site_title = lazy(lambda: f'{_site_name()} Admin', str)()
admin.site.index_title = 'Platform administration'


def root_redirect(request):
    from django.conf import settings
    if settings.ANGULAR_FRONTEND:
        return spa.index(request)   # the Angular app, which opens the Dashboard
    return redirect('analytics:metrics')


urlpatterns = [
    path('', root_redirect, name='root'),
    path('admin/', admin.site.urls),
    path('api/v1/', include(('apps.api.v1.urls', 'api-v1'), namespace='api-v1')),
    path('api/app/', include('apps.api.app.urls')),          # the Angular app's API (session auth)
    # Browsers ask for /favicon.ico on their own (JSON pages, admin, file downloads): the app's icon, not a 404.
    # The Angular app used to live under /app/: old links, bookmarks and installed apps move to the same page at the root.
    re_path(r'^app(?:/(?P<path>.*))?$', spa.legacy, name='spa-legacy'),
    path('accounts/', include('apps.usermanagement.users.auth_urls')),
    path('legal/', include('apps.core.siteinfo.urls')),   # Terms of Use, Privacy Policy (Django admin > Site information)
    path('users/', include(('apps.usermanagement.users.urls', 'usercore'), namespace='users')),
    path('profile/', include(('apps.usermanagement.profiles.urls', 'profilecore'), namespace='profiles')),
    path('properties/', include(('apps.properties.core.urls', 'propertycore'), namespace='properties')),
    path('notifications/', include(('apps.notifications.inbox.urls', 'notificationsinbox'), namespace='notifications')),
    path('announcements/', include(('apps.notifications.announcements.urls', 'notificationsannouncements'), namespace='announcements')),
    path('analytics/', include(('apps.analytics.metrics.urls', 'analyticsmetrics'), namespace='analytics')),
    path('reports/', include(('apps.powerbi.embedded.urls', 'powerbiembedded'), namespace='powerbi')),
    path('dataops/', include(('apps.dataops.files.urls', 'dataopsfiles'), namespace='dataops')),
    path('planning/budget/', include(('apps.planning.budget.urls', 'planningbudget'), namespace='budget')),
    path('planning/forecast/', include(('apps.planning.forecast.urls', 'planningforecast'), namespace='forecast')),
    path('planning/actual/', include(('apps.planning.budget.actual_urls', 'planningactual'), namespace='actual')),
    path('help/', include(('apps.helpcenter.urls', 'helpcenter'), namespace='help')),
    path('planning/exchange-rates/', include(('apps.planning.exchange.urls', 'planningexchange'), namespace='exchange')),
    path('jobs/', include(('apps.jobs.urls', 'jobs'), namespace='jobs')),
    path('billing/', include('apps.finance.urls')),   # public invoice and contract links (no sign-in)
    path('settings/mappings/', include(('apps.settings.mappings.urls', 'settingsmappings'), namespace='settings_mappings')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    if apps.is_installed('django_browser_reload'):
        urlpatterns.append(path('__reload__/', include('django_browser_reload.urls')))
elif settings.SERVE_MEDIA:
    # Uploaded files (avatars, logos) on a host with no front server for /media/ (see SERVE_MEDIA).
    urlpatterns.append(re_path(r'^%s(?P<path>.*)$' % settings.MEDIA_URL.lstrip('/'), serve_media, {'document_root': settings.MEDIA_ROOT}))

# Last: every other path is the Angular app (frontend/, built), served at the site root: its pages (/dashboard,
# /reports/groups/x), its build files (/main-ABC.js, /ngsw-worker.js, /favicon.ico) and its 404 page.
urlpatterns.append(re_path(r'^(?P<path>.*)$', spa.index, name='spa-path'))
