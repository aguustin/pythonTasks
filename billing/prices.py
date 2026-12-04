"""
Actualización de precios de las suscripciones activas (por ejemplo, al cambiar BILLING_USD_ARS).

1. `python manage.py actualizar_precios` muestra qué suscripciones cambiarían y cuánto (no cambia nada).
2. `python manage.py actualizar_precios --aplicar` lo programa: si el precio sube, se avisa por email a
   los propietarios y rige desde dentro de BILLING_PRICE_NOTICE_DAYS días; si baja, rige ya.
3. El cron diario (`aplicar_precios`, dentro de `tareas_diarias`) cambia el monto en Mercado Pago
   cuando llega la fecha. Si Mercado Pago falla, se reintenta al día siguiente.

Las suscripciones nuevas ya se crean con el precio del día (billing.services.price_ars).
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from billing import mercadopago as mp
from billing.models import Subscription
from billing.services import price_ars
from tasksManager.mail import send_template
from workspaces import plans
from workspaces.models import Membership, OrgRole


def _fmt(amount):
    return f'${int(amount):,}'.replace(',', '.')


def changes():
    """[(suscripción, precio nuevo)] de las activas cuyo precio difiere del de hoy (y no está ya programado)."""
    if not settings.BILLING_USD_ARS:
        return []
    out = []
    for sub in Subscription.objects.filter(status=Subscription.Status.AUTHORIZED).select_related('organization'):
        new = price_ars(sub.plan, sub.cycle)
        if new != sub.amount_ars and new != sub.new_amount_ars:
            out.append((sub, new))
    return out


def schedule(now=None):
    """Programa los cambios y avisa los aumentos. Devuelve cuántos programó."""
    now = now or timezone.now()
    count = 0
    for sub, new in changes():
        raise_price = new > sub.amount_ars
        sub.new_amount_ars = new
        sub.new_amount_from = now + timedelta(days=settings.BILLING_PRICE_NOTICE_DAYS) if raise_price else now
        sub.save(update_fields=['new_amount_ars', 'new_amount_from', 'updated_at'])
        if raise_price:
            _notify(sub)
        count += 1
    return count


def _notify(sub):
    org = sub.organization
    plan = plans.PLANS[sub.plan].name
    period = 'por año' if sub.cycle == Subscription.Cycle.ANNUAL else 'por mes'
    body = (f'Desde el {sub.new_amount_from:%d/%m/%Y}, el plan {plan} de {org.name} pasa de {_fmt(sub.amount_ars)} '
            f'a {_fmt(sub.new_amount_ars)} {period}. Mercado Pago va a cobrar el nuevo monto automáticamente. '
            'Si no querés seguir, podés cancelar la suscripción desde Configuración antes de esa fecha.')
    owners = Membership.objects.filter(organization=org, role=OrgRole.OWNER, user__is_active=True).select_related('user')
    for m in owners:
        send_template('billing_notice', m.user.email, f'Cambio de precio del plan {plan}', {
            'title': f'Nuevo precio del plan {plan}', 'body': body,
            'url': f'{settings.FRONTEND_URL}/configuracion/plan',
        })


def apply_due(now=None):
    """Aplica en Mercado Pago los cambios que ya rigen. Devuelve (aplicados, fallidos)."""
    now = now or timezone.now()
    done = failed = 0
    due = Subscription.objects.filter(new_amount_ars__isnull=False, new_amount_from__lte=now)
    for sub in due:
        if sub.status != Subscription.Status.AUTHORIZED:  # cancelada o pausada: el cambio ya no corre
            sub.new_amount_ars = sub.new_amount_from = None
            sub.save(update_fields=['new_amount_ars', 'new_amount_from', 'updated_at'])
            continue
        try:
            if mp.enabled() and sub.mp_preapproval_id:
                mp.update_amount(sub.mp_preapproval_id, sub.new_amount_ars)
        except mp.MercadoPagoError:
            failed += 1
            continue
        sub.amount_ars = sub.new_amount_ars
        sub.new_amount_ars = sub.new_amount_from = None
        sub.save(update_fields=['amount_ars', 'new_amount_ars', 'new_amount_from', 'updated_at'])
        done += 1
    return done, failed
