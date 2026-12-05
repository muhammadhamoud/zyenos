from django.urls import path

from apps.planning.budget import views as plan
from apps.planning.forecast import views

F = 'forecast'

urlpatterns = [
    path('', views.ForecastHomeView.as_view(), name='home'),
    path('system/', views.SystemForecastView.as_view(), name='system'),
    path('system/run/', views.SystemRunView.as_view(), name='system-run'),
    path('system/apply/', views.SystemApplyView.as_view(), name='system-apply'),
    # the user forecast: the Budget pages for versions of kind forecast
    path('template/', plan.TemplateDownloadView.as_view(kind=F), name='template'),
    path('template/jobs/<int:pk>/', plan.TemplateJobView.as_view(kind=F), name='template-job'),
    path('template/jobs/<int:pk>/file/', plan.TemplateFileView.as_view(kind=F), name='template-file'),
    path('trend/days/', plan.TrendDaysView.as_view(kind=F), name='trend-days'),
    path('versions/new/', plan.VersionCreateView.as_view(kind=F), name='version-create'),
    path('versions/<int:pk>/', plan.VersionDetailView.as_view(kind=F), name='version'),
    path('versions/<int:pk>/upload/', plan.VersionUploadView.as_view(kind=F), name='upload'),
    path('versions/<int:pk>/action/', plan.VersionActionView.as_view(kind=F), name='action'),
    path('versions/<int:pk>/edit/', plan.EditorView.as_view(kind=F), name='editor'),
    path('versions/<int:pk>/grid/', plan.GridView.as_view(kind=F), name='grid'),
]
