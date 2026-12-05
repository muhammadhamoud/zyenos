from django.urls import path

from apps.usermanagement.users.views import (
    UserCreateView,
    UserDetailView,
    UserListView,
    UserSendWelcomeView,
    UsernameSuggestionView,
    UserToggleActiveView,
    UserUpdateView,
)

urlpatterns = [
    path('', UserListView.as_view(), name='list'),
    path('create/', UserCreateView.as_view(), name='create'),
    path('suggest-username/', UsernameSuggestionView.as_view(), name='suggest-username'),
    path('<int:pk>/', UserDetailView.as_view(), name='detail'),
    path('<int:pk>/edit/', UserUpdateView.as_view(), name='update'),
    path('<int:pk>/toggle-active/', UserToggleActiveView.as_view(), name='toggle-active'),
    path('<int:pk>/send-welcome/', UserSendWelcomeView.as_view(), name='send-welcome'),
]
