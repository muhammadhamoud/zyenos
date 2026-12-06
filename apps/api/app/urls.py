from django.urls import path

from apps.api.app import views

app_name = 'api-app'

urlpatterns = [
    path('bootstrap/', views.BootstrapView.as_view(), name='bootstrap'),
    path('scope/', views.ScopeView.as_view(), name='scope'),
    path('scope/options/', views.ScopeOptionsView.as_view(), name='scope-options'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
]
