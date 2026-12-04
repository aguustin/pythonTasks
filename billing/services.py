"""
Cobro de los planes con Mercado Pago.

Flujo: un propietario elige plan y ciclo → se crea la suscripción pendiente en Mercado Pago y se lo
manda al checkout (`init_point`) → Mercado Pago avisa por webhook (firmado) y, al volver, la app
sincroniza → con la suscripción `authorized` la organización pasa al plan. Si ya tenía otra
suscripción activa, esa se cancela (cambio de plan).

Precio: el de referencia en dólares por la cotización BILLING_USD_ARS, en pesos enteros. El anual
cobra BILLING_ANNUAL_MONTHS meses (10 = dos meses gratis).
"""
import calendar
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from billing import mercadopago as mp
from billing.models import Payment, Subscription
from workspaces import audit, plans
from workspaces.models import AuditEvent, Organization

Status = Subscription.Status
MP_STATUS = {'pending': Status.PENDING, 'authorized': Status.AUTHORIZED, 'paused': Status.PAUSED, 'cancelled': Status.CANCELLED}


class MercadoPagoRejected(APIException):
    """Mercado Pago rechazó el pedido: 400 con su motivo (un 5xx se mostraría como error genérico)."""

    status_code = 400
    default_code = 'mercadopago_error'

    def __init__(self, error):
        reason = getattr(error, 'reason', '')
        if 'rate_limit' in reason or '429' in str(error):
            super().__init__('Mercado Pago está recibiendo demasiados pedidos. Esperá unos minutos y volvé a intentar.')
            return
        super().__init__(f'Mercado Pago no aceptó el pedido: {reason}' if reason else f'{error} Probá de nuevo en unos minutos.')


class BillingUnavailable(APIException):
    status_code = 400  # no 503: el frontend oculta el texto de los 5xx
    default_detail = 'El cobro todavía no está configurado. Escribinos para cambiar de plan.'
    default_code = 'billing_unavailable'


def months(cycle):
    return 12 if cycle == Subscription.Cycle.ANNUAL else 1


SIMULATED_RATE = 1000  # cotización de ejemplo del modo simulado


def simulated():
    return bool(getattr(settings, 'BILLING_SIMULATE', False)) and not mp.enabled()


def usd_rate():
    return settings.BILLING_USD_ARS or (SIMULATED_RATE if simulated() else 0)


def price_ars(plan_code, cycle):
    plan = plans.PLANS[plan_code]
    billed_months = settings.BILLING_ANNUAL_MONTHS if cycle == Subscription.Cycle.ANNUAL else 1
    amount = Decimal(plan.price_usd) * Decimal(str(usd_rate())) * billed_months
    return amount.quantize(Decimal('1'), rounding=ROUND_HALF_UP)


def current(organization):
    return organization.subscriptions.filter(status=Status.AUTHORIZED).first()


def add_months(dt, n):
    month = dt.month - 1 + n
    year, month = dt.year + month // 12, month % 12 + 1
    return dt.replace(year=year, month=month, day=min(dt.day, calendar.monthrange(year, month)[1]))


# Al autorizarse, el primer cobro está en curso: se da un margen hasta que llegue aprobado.
PROVISIONAL_DAYS = 3


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


REASON_MAX = 60  # límite de Mercado Pago para el texto de la suscripción


def checkout_reason(plan, cycle, organization):
    """Texto que ve el cliente en Mercado Pago: "Projects Equipo anual · Kiosco Centro" (máx. 60)."""
    base = f'Projects {plan.name} {Subscription.Cycle(cycle).label.lower()}'
    room = REASON_MAX - len(base) - 3
    name = organization.name.strip()
    if room < 4:
        return base[:REASON_MAX]
    if len(name) > room:
        name = name[: room - 1].rstrip() + '…'
    return f'{base} · {name}'


def start_checkout(organization, user, plan_code, cycle, payer_email):
    if not simulated() and (not mp.enabled() or not settings.BILLING_USD_ARS):
        raise BillingUnavailable()
    if plan_code not in plans.PLANS or plan_code == plans.FREE:
        raise ValidationError({'plan': 'Elegí un plan pago.'})
    if cycle not in Subscription.Cycle.values:
        raise ValidationError({'cycle': 'Elegí mensual o anual.'})
    active = current(organization)
    overdue = plans.billing_state(organization) in (plans.GRACE, plans.READ_ONLY)
    if active and active.plan == plan_code and active.cycle == cycle and not overdue:
        raise ValidationError('Ya tenés ese plan activo.')

    sub = Subscription.objects.create(
        organization=organization, plan=plan_code, cycle=cycle, payer_email=payer_email,
        amount_ars=price_ars(plan_code, cycle), created_by=user,
    )
    plan = plans.PLANS[plan_code]
    if simulated():
        return _simulate(sub)
    try:
        data = mp.create_preapproval(
            reason=checkout_reason(plan, cycle, organization),
            external_reference=f'org-{organization.pk}-sub-{sub.pk}',
            payer_email=payer_email, amount=sub.amount_ars, months=months(cycle),
            # Sin parámetros: Mercado Pago agrega ?preapproval_id=… al volver (la app lo usa para sincronizar).
            back_url=f'{settings.FRONTEND_URL}/configuracion/plan',
        )
    except mp.MercadoPagoError as e:
        sub.delete()
        raise MercadoPagoRejected(e) from e
    sub.mp_preapproval_id = data.get('id')
    sub.init_point = data.get('init_point', '')
    sub.save(update_fields=['mp_preapproval_id', 'init_point', 'updated_at'])
    return sub


@transaction.atomic
def _simulate(sub):
    """Modo simulado (desarrollo): la suscripción queda autorizada y pagada al instante."""
    import uuid

    sub.mp_preapproval_id = f'sim-{uuid.uuid4().hex[:12]}'
    sub.save(update_fields=['mp_preapproval_id', 'updated_at'])
    sub = apply_preapproval(sub, {'status': 'authorized'})
    now = timezone.now()
    Payment.objects.create(subscription=sub, mp_id=f'{sub.mp_preapproval_id}-1', status='approved',
                           amount_ars=sub.amount_ars, paid_at=now)
    Subscription.objects.filter(pk=sub.pk).update(last_payment_at=now)
    Organization.objects.filter(pk=sub.organization_id).update(paid_until=add_months(now, months(sub.cycle)))
    sub.refresh_from_db()
    return sub


@transaction.atomic
def apply_preapproval(sub, data, request=None):
    """Aplica el estado que informa Mercado Pago a la suscripción (y al plan de la organización)."""
    sub = Subscription.objects.select_for_update().get(pk=sub.pk)
    new_status = MP_STATUS.get(data.get('status'), sub.status)
    was = sub.status
    sub.status = new_status
    sub.next_payment_date = _parse_dt(data.get('next_payment_date')) or sub.next_payment_date
    sub.save(update_fields=['status', 'next_payment_date', 'updated_at'])

    org = Organization.objects.select_for_update().get(pk=sub.organization_id)
    if new_status == Status.AUTHORIZED and was != Status.AUTHORIZED:
        # Cambio de plan: la suscripción anterior se cancela (en Mercado Pago y acá).
        for old in org.subscriptions.filter(status=Status.AUTHORIZED).exclude(pk=sub.pk):
            _cancel_remote(old)
            old.status = Status.CANCELLED
            old.save(update_fields=['status', 'updated_at'])
        before = plans.plan_of(org).name
        changed = org.plan != sub.plan or before != plans.PLANS[sub.plan].name
        provisional = timezone.now() + timedelta(days=PROVISIONAL_DAYS)
        if sub.last_payment_at:  # el cobro aprobado llegó antes que la autorización
            provisional = max(provisional, add_months(sub.last_payment_at, months(sub.cycle)))
        org.plan = sub.plan
        org.cancel_at_period_end = False
        org.paid_until = max(org.paid_until, provisional) if org.paid_until else provisional
        org.billing_notice = ''
        org.save(update_fields=['plan', 'cancel_at_period_end', 'paid_until', 'billing_notice'])
        if changed:
            audit.record(request, org.pk, AuditEvent.Verb.ORG_PLAN_CHANGED, target=plans.PLANS[sub.plan].name,
                         **{'from': before, 'cycle': sub.cycle})
    elif new_status == Status.CANCELLED and was == Status.AUTHORIZED and not org.subscriptions.filter(status=Status.AUTHORIZED).exists():
        # Cancelada desde Mercado Pago: igual que cancelar en la app (Gratis al terminar lo pagado).
        org.cancel_at_period_end = True
        org.save(update_fields=['cancel_at_period_end'])
    # Pausada (cobros rechazados): no se extiende `paid_until`, así que al vencer pasa a gracia y
    # después a solo lectura (workspaces.plans.billing_state).
    return sub


def _cancel_remote(sub):
    if sub.mp_preapproval_id and mp.enabled():
        try:
            mp.cancel_preapproval(sub.mp_preapproval_id)
        except mp.MercadoPagoError:
            pass  # se reintenta a mano desde Mercado Pago; acá queda cancelada igual


def sync(sub, request=None):
    """Trae el estado desde Mercado Pago (al volver del checkout, o si no llegó el webhook)."""
    if not sub.mp_preapproval_id or not mp.enabled():
        return sub
    try:
        data = mp.get_preapproval(sub.mp_preapproval_id)
    except mp.MercadoPagoError as e:
        raise MercadoPagoRejected(e) from e
    return apply_preapproval(sub, data, request)


def cancel(organization, request):
    """
    Cancela la suscripción: no se cobra más y, al terminar lo pagado, pasa a Gratis (sin gracia ni
    solo lectura). Con el pago vencido sirve para salir de la solo lectura pasando a Gratis ya.
    """
    sub = current(organization)
    overdue = plans.billing_state(organization) in (plans.GRACE, plans.READ_ONLY)
    if sub is None and not overdue:
        raise ValidationError('No hay una suscripción activa.')
    if sub is not None:
        if mp.enabled() and sub.mp_preapproval_id:
            try:
                mp.cancel_preapproval(sub.mp_preapproval_id)
            except mp.MercadoPagoError as e:
                raise MercadoPagoRejected(e) from e
        sub.status = Status.CANCELLED
        sub.save(update_fields=['status', 'updated_at'])
    name = plans.PLANS.get(organization.plan, plans.PLANS[plans.FREE]).name
    organization.cancel_at_period_end = True
    if organization.paid_until is None:  # plan sin fecha de pago: pasa a Gratis ya
        organization.paid_until = timezone.now()
    organization.save(update_fields=['cancel_at_period_end', 'paid_until'])
    audit.record(request, organization.pk, AuditEvent.Verb.ORG_SUBSCRIPTION_CANCELLED, target=name)
    return sub


def record_payment(payment_id):
    """Registra un cobro (authorized_payment) y lo asocia a su suscripción."""
    data = mp.get_authorized_payment(payment_id)
    sub = Subscription.objects.filter(mp_preapproval_id=data.get('preapproval_id')).first()
    if sub is None:
        return None
    payment_status = (data.get('payment') or {}).get('status') or data.get('status') or ''
    paid_at = _parse_dt(data.get('date_created')) or timezone.now()
    payment, _ = Payment.objects.update_or_create(mp_id=str(payment_id), defaults={
        'subscription': sub, 'status': payment_status[:32],
        'amount_ars': data.get('transaction_amount'), 'paid_at': paid_at,
    })
    if payment_status == 'approved':
        Subscription.objects.filter(pk=sub.pk).update(last_payment_at=paid_at)
        # Cada cobro aprobado extiende lo pagado un ciclo desde la fecha del cobro.
        with transaction.atomic():
            org = Organization.objects.select_for_update().get(pk=sub.organization_id)
            until = add_months(paid_at, months(sub.cycle))
            if org.plan == sub.plan and sub.status == Status.AUTHORIZED and (org.paid_until is None or until > org.paid_until):
                org.paid_until = until
                org.billing_notice = ''
                org.save(update_fields=['paid_until', 'billing_notice'])
    return payment


def summary(organization):
    sub = current(organization)
    pending = organization.subscriptions.filter(status=Status.PENDING).first()
    cycles = (Subscription.Cycle.MONTHLY, Subscription.Cycle.ANNUAL)
    rate = usd_rate()
    return {
        'enabled': (mp.enabled() and bool(rate)) or simulated(),
        'simulated': simulated(),
        'prices_ars': {
            code: {c: str(price_ars(code, c)) for c in cycles} for code in plans.PLANS if code != plans.FREE
        } if rate else {},
        'annual_months': settings.BILLING_ANNUAL_MONTHS,
        'subscription': _sub(sub),
        'pending': _sub(pending),
    }


def _sub(sub):
    if sub is None:
        return None
    return {
        'id': sub.pk, 'plan': sub.plan, 'plan_name': plans.PLANS[sub.plan].name, 'cycle': sub.cycle,
        'status': sub.status, 'amount_ars': str(sub.amount_ars), 'payer_email': sub.payer_email,
        'next_payment_date': sub.next_payment_date, 'last_payment_at': sub.last_payment_at,
        'init_point': sub.init_point if sub.status == Status.PENDING else '',
        'new_amount_ars': str(sub.new_amount_ars) if sub.new_amount_ars is not None else None,
        'new_amount_from': sub.new_amount_from,
    }
