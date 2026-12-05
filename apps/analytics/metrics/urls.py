from django.urls import path

from apps.analytics.metrics.views import MetricsView

# Namespace `analytics` (config/urls.py): the Dashboard is analytics:metrics.
urlpatterns = [
    path('metrics/', MetricsView.as_view(), name='metrics'),
]
