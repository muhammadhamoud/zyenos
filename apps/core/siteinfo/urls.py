from django.urls import path

from apps.core.siteinfo.views import LegalPageView

urlpatterns = [
    path('terms/', LegalPageView.as_view(kind='terms'), name='legal-terms'),
    path('privacy/', LegalPageView.as_view(kind='privacy'), name='legal-privacy'),
]
