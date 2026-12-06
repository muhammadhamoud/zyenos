from django.urls import path

from apps.api.app import views

app_name = 'api-app'

urlpatterns = [
    path('bootstrap/', views.BootstrapView.as_view(), name='bootstrap'),
    path('scope/', views.ScopeView.as_view(), name='scope'),
    path('scope/options/', views.ScopeOptionsView.as_view(), name='scope-options'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('reports/', views.ReportGroupsView.as_view(), name='report-groups'),
    path('reports/groups/<slug:slug>/', views.ReportGroupView.as_view(), name='report-group'),
    path('reports/reports/<slug:slug>/embed/', views.ReportEmbedView.as_view(), name='report-embed'),
]
