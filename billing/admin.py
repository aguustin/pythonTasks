from django.contrib import admin

from billing.models import Payment, Subscription, WebhookEvent


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ['mp_id', 'status', 'amount_ars', 'paid_at', 'created_at']


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ['id', 'organization', 'plan', 'cycle', 'status', 'amount_ars', 'next_payment_date', 'created_at']
    list_filter = ['status', 'plan', 'cycle']
    search_fields = ['organization__name', 'payer_email', 'mp_preapproval_id']
    inlines = [PaymentInline]


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ['id', 'topic', 'resource_id', 'processed_at', 'error', 'created_at']
    list_filter = ['topic']
