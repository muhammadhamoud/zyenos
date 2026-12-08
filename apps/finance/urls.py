from django.urls import path

from . import views

app_name = 'finance'

urlpatterns = [
    path('invoice/<str:token>/', views.invoice_view, name='invoice'),
    path('invoice/<str:token>/pdf/', views.invoice_pdf_view, name='invoice-pdf'),
    path('invoice/<str:token>/pay/', views.invoice_pay_view, name='invoice-pay'),
    path('stripe/webhook/', views.stripe_webhook, name='stripe-webhook'),
    path('credit-note/<str:token>/pdf/', views.credit_note_pdf_view, name='credit-note-pdf'),
    path('contract/<str:token>/', views.contract_view, name='contract'),
    path('contract/<str:token>/pdf/', views.contract_pdf_view, name='contract-pdf'),
]
