from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

from .viewsets import (
    AnnouncementViewSet, DashboardSummaryAPIView, ExpectedFileDefinitionViewSet,
    FileRecordViewSet, LoginAPIView, LogoutAPIView, MeAPIView, MetricsDataViewSet,
    NotificationViewSet, OrganizationViewSet, PowerBIReportViewSet,
    ProfileViewSet, PropertyDailyMetricViewSet, PropertyViewSet, ReportGroupViewSet,
    SearchAPIView, SettingsAPIView, SourceSystemViewSet, UserPropertyAccessViewSet,
    UserViewSet,
)

router = DefaultRouter()
router.register('users', UserViewSet, basename='users')
router.register('profiles', ProfileViewSet, basename='profiles')
router.register('organizations', OrganizationViewSet, basename='organizations')
router.register('properties', PropertyViewSet, basename='properties')
router.register('user-property-access', UserPropertyAccessViewSet, basename='user-property-access')
router.register('notifications', NotificationViewSet, basename='notifications')
router.register('announcements', AnnouncementViewSet, basename='announcements')
router.register('report-groups', ReportGroupViewSet, basename='report-groups')
router.register('reports', PowerBIReportViewSet, basename='reports')
router.register('source-systems', SourceSystemViewSet, basename='source-systems')
router.register('expected-files', ExpectedFileDefinitionViewSet, basename='expected-files')
router.register('files', FileRecordViewSet, basename='files')
router.register('property-daily-metrics', PropertyDailyMetricViewSet, basename='property-daily-metrics')
router.register('metrics-data', MetricsDataViewSet, basename='metrics-data')

urlpatterns = [
    path('', include(router.urls)),
    path('auth/login/', LoginAPIView.as_view(), name='api-login'),
    path('auth/logout/', LogoutAPIView.as_view(), name='api-logout'),
    path('auth/me/', MeAPIView.as_view(), name='api-me'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('auth/token/verify/', TokenVerifyView.as_view(), name='token-verify'),
    path('dashboard/summary/', DashboardSummaryAPIView.as_view(), name='dashboard-summary'),
    path('search/', SearchAPIView.as_view(), name='api-search'),
    path('settings/', SettingsAPIView.as_view(), name='api-settings'),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api-v1:schema'), name='swagger-ui'),
    path('redoc/', SpectacularRedocView.as_view(url_name='api-v1:schema'), name='redoc'),
]
