from django.urls import path

from apps.usermanagement.profiles.views import ProfileEditRedirectView, ProfileView, ThemePreferenceView

urlpatterns = [
    path('', ProfileView.as_view(), name='detail'),
    path('theme/', ThemePreferenceView.as_view(), name='theme'),
    # Kept so old links and the menu entries still work; both open the single profile page.
    path('edit/', ProfileEditRedirectView.as_view(), name='update'),
    path('password/', ProfileEditRedirectView.as_view(), name='change-password'),
]
