from django.urls import path

from apps.helpcenter import views

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('articles/', views.ArticleListView.as_view(), name='articles'),
    path('articles/<slug:slug>/', views.ArticleView.as_view(), name='article'),
    path('articles/<slug:slug>/file/', views.ArticleFileView.as_view(), name='article-file'),
    path('manage/', views.ManageView.as_view(), name='manage'),
    path('manage/new/', views.ArticleEditView.as_view(), name='article-new'),
    path('manage/<int:pk>/', views.ArticleEditView.as_view(), name='article-edit'),
    path('manage/preview/', views.PreviewView.as_view(), name='preview'),
    path('tickets/', views.TicketListView.as_view(), name='tickets'),
    path('tickets/new/', views.TicketCreateView.as_view(), name='ticket-new'),
    path('tickets/<int:pk>/', views.TicketView.as_view(), name='ticket'),
    path('tickets/<int:pk>/files/<int:msg>/', views.TicketFileView.as_view(), name='ticket-file'),
    path('chat/', views.ChatView.as_view(), name='chat'),
]
