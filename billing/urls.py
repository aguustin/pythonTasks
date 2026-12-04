from django.urls import path

from billing import views

urlpatterns = [
    path('organizations/<int:org_pk>/billing/', views.OrganizationBillingView.as_view(), name='org-billing'),
    path('organizations/<int:org_pk>/billing/sync/', views.BillingSyncView.as_view(), name='org-billing-sync'),
    path('organizations/<int:org_pk>/billing/cancel/', views.BillingCancelView.as_view(), name='org-billing-cancel'),
    path('billing/mercadopago/webhook/', views.MercadoPagoWebhookView.as_view(), name='mercadopago-webhook'),
]
