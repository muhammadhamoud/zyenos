from django.urls import path

from .views import ActiveJobsView, JobCancelView, JobDetailView, JobFeedView, JobFileView, JobListView

app_name = 'jobs'

urlpatterns = [
    path('', JobListView.as_view(), name='list'),
    path('active/', ActiveJobsView.as_view(), name='active'),
    path('feed/', JobFeedView.as_view(), name='feed'),
    path('<int:pk>/file/', JobFileView.as_view(), name='file'),
    path('<int:pk>/', JobDetailView.as_view(), name='detail'),
    path('<int:pk>/cancel/', JobCancelView.as_view(), name='cancel'),
]
