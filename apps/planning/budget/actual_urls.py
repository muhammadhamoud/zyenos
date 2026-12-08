"""Actual update (Budget & Forecast): the Budget pages for versions of kind actual (rules: actuals.py)."""
from django.urls import path

from apps.planning.budget import views as plan

A = 'actual'

urlpatterns = [
    path('', plan.BudgetHomeView.as_view(kind=A), name='home'),
    path('template/', plan.TemplateDownloadView.as_view(kind=A), name='template'),
    path('template/jobs/<int:pk>/', plan.TemplateJobView.as_view(kind=A), name='template-job'),
    path('template/jobs/<int:pk>/file/', plan.TemplateFileView.as_view(kind=A), name='template-file'),
    path('trend/days/', plan.TrendDaysView.as_view(kind=A), name='trend-days'),
    path('versions/new/', plan.VersionCreateView.as_view(kind=A), name='version-create'),
    path('versions/<int:pk>/', plan.VersionDetailView.as_view(kind=A), name='version'),
    path('versions/<int:pk>/upload/', plan.VersionUploadView.as_view(kind=A), name='upload'),
    path('versions/<int:pk>/action/', plan.VersionActionView.as_view(kind=A), name='action'),
    path('versions/<int:pk>/edit/', plan.EditorView.as_view(kind=A), name='editor'),
    path('versions/<int:pk>/grid/', plan.GridView.as_view(kind=A), name='grid'),
]
