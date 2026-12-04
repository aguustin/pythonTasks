from django.conf import settings
from django.db import models

from workspaces.plans import PLAN_CHOICES


class Subscription(models.Model):
    """
    Suscripción de Mercado Pago (preapproval) de una organización. Puede haber varias en el
    historial; la vigente es la última `authorized`. Al autorizarse una nueva, la anterior se cancela.
    """

    class Cycle(models.TextChoices):
        MONTHLY = 'monthly', 'Mensual'
        ANNUAL = 'annual', 'Anual'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pendiente de pago'
        AUTHORIZED = 'authorized', 'Activa'
        PAUSED = 'paused', 'Pausada'
        CANCELLED = 'cancelled', 'Cancelada'

    organization = models.ForeignKey('workspaces.Organization', on_delete=models.CASCADE, related_name='subscriptions')
    plan = models.CharField(max_length=12, choices=PLAN_CHOICES)
    cycle = models.CharField(max_length=8, choices=Cycle.choices, default=Cycle.MONTHLY)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    amount_ars = models.DecimalField(max_digits=12, decimal_places=2)
    # Cambio de precio programado (billing.prices): desde `new_amount_from` se cobra `new_amount_ars`.
    new_amount_ars = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    new_amount_from = models.DateTimeField(null=True, blank=True)
    payer_email = models.EmailField()
    mp_preapproval_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    init_point = models.URLField(max_length=500, blank=True, default='')
    next_payment_date = models.DateTimeField(null=True, blank=True)
    last_payment_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'suscripción'
        verbose_name_plural = 'suscripciones'
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.organization} · {self.plan} {self.cycle} · {self.status}'


class Payment(models.Model):
    """Cobro de una suscripción (authorized_payment de Mercado Pago). Solo registro."""

    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='payments')
    mp_id = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=32)  # approved, rejected, pending… (tal como lo manda MP)
    amount_ars = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'cobro'
        ordering = ['-created_at', '-id']


class WebhookEvent(models.Model):
    """Notificaciones recibidas de Mercado Pago (para auditar y no procesar dos veces la misma)."""

    request_id = models.CharField(max_length=80, unique=True)
    topic = models.CharField(max_length=60)
    resource_id = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
