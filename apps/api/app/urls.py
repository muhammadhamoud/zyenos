from django.urls import path

from apps.api.app import dataops, help as help_api, inbox, views

app_name = 'api-app'

urlpatterns = [
    path('bootstrap/', views.BootstrapView.as_view(), name='bootstrap'),
    path('scope/', views.ScopeView.as_view(), name='scope'),
    path('scope/options/', views.ScopeOptionsView.as_view(), name='scope-options'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('reports/', views.ReportGroupsView.as_view(), name='report-groups'),
    path('reports/groups/<slug:slug>/', views.ReportGroupView.as_view(), name='report-group'),
    path('reports/reports/<slug:slug>/embed/', views.ReportEmbedView.as_view(), name='report-embed'),
    path('notifications/', inbox.NotificationsView.as_view(), name='notifications'),
    path('notifications/read-all/', inbox.NotificationReadAllView.as_view(), name='notifications-read-all'),
    path('notifications/<int:pk>/read/', inbox.NotificationReadView.as_view(), name='notification-read'),
    path('announcements/', inbox.AnnouncementsView.as_view(), name='announcements'),
    path('announcements/<int:pk>/dismiss/', inbox.AnnouncementDismissView.as_view(), name='announcement-dismiss'),
    path('help/', help_api.HelpHomeView.as_view(), name='help-home'),
    path('help/articles/', help_api.HelpArticlesView.as_view(), name='help-articles'),
    path('help/articles/<slug:slug>/', help_api.HelpArticleView.as_view(), name='help-article'),
    path('help/articles/<slug:slug>/feedback/', help_api.HelpArticleFeedbackView.as_view(), name='help-article-feedback'),
    path('help/tickets/', help_api.HelpTicketsView.as_view(), name='help-tickets'),
    path('help/tickets/new/', help_api.HelpTicketNewView.as_view(), name='help-ticket-new'),
    path('help/tickets/<int:pk>/', help_api.HelpTicketView.as_view(), name='help-ticket'),
    path('help/tickets/<int:pk>/reply/', help_api.HelpTicketReplyView.as_view(), name='help-ticket-reply'),
    path('help/tickets/<int:pk>/status/', help_api.HelpTicketStatusView.as_view(), name='help-ticket-status'),
    path('help/tickets/<int:pk>/manage/', help_api.HelpTicketManageView.as_view(), name='help-ticket-manage'),
    path('help/chat/', help_api.HelpChatView.as_view(), name='help-chat'),
    path('dataops/', dataops.DataOpsOverviewView.as_view(), name='dataops'),
    path('dataops/requests/', dataops.DataOpsRequestsView.as_view(), name='dataops-requests'),
    path('dataops/day/<int:pk>/<str:date>/', dataops.DataOpsDayView.as_view(), name='dataops-day'),
    path('dataops/day/<int:pk>/<str:date>/upload/', dataops.DataOpsUploadView.as_view(), name='dataops-upload'),
    path('dataops/day/<int:pk>/<str:date>/request/', dataops.DataOpsRequestView.as_view(), name='dataops-request'),
    path('dataops/day/<int:pk>/<str:date>/resolve/', dataops.DataOpsResolveView.as_view(), name='dataops-resolve'),
]
