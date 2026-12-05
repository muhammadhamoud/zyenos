from django.urls import path

from apps.planning.budget import views

urlpatterns = [
    path('', views.BudgetHomeView.as_view(), name='home'),
    path('template/', views.TemplateDownloadView.as_view(), name='template'),
    path('template/jobs/<int:pk>/', views.TemplateJobView.as_view(), name='template-job'),
    path('template/jobs/<int:pk>/file/', views.TemplateFileView.as_view(), name='template-file'),
    path('trend/days/', views.TrendDaysView.as_view(), name='trend-days'),
    path('versions/new/', views.VersionCreateView.as_view(), name='version-create'),
    path('versions/<int:pk>/', views.VersionDetailView.as_view(), name='version'),
    path('versions/<int:pk>/upload/', views.VersionUploadView.as_view(), name='upload'),
    path('versions/<int:pk>/action/', views.VersionActionView.as_view(), name='action'),
    path('versions/<int:pk>/edit/', views.EditorView.as_view(), name='editor'),
    path('versions/<int:pk>/grid/', views.GridView.as_view(), name='grid'),
]
