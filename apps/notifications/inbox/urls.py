from django.urls import path

from apps.notifications.inbox.views import (
    NotificationCreateView,
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
    NotificationOpenView,
    NotificationUpdateView,
)

urlpatterns = [
    path('', NotificationListView.as_view(), name='list'),
    path('<int:pk>/open/', NotificationOpenView.as_view(), name='open'),
    path('create/', NotificationCreateView.as_view(), name='create'),
    path('<int:pk>/edit/', NotificationUpdateView.as_view(), name='update'),
    path('<int:pk>/read/', NotificationMarkReadView.as_view(), name='mark-read'),
    path('mark-all-read/', NotificationMarkAllReadView.as_view(), name='mark-all-read'),
]
