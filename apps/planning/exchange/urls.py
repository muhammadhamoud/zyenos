from django.urls import path

from apps.planning.exchange import views

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('currencies/', views.CurrencyListView.as_view(), name='currencies'),
    path('<int:pk>/', views.TableView.as_view(), name='table'),
    path('<int:pk>/settings/', views.TableSettingsView.as_view(), name='settings'),
    path('<int:pk>/copy/', views.TableCopyView.as_view(), name='copy'),
    path('<int:pk>/template/', views.TemplateDownloadView.as_view(), name='template'),
    path('<int:pk>/import/', views.ImportView.as_view(), name='import'),
]
