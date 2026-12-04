"""
Avisos por email a los propietarios sobre la cuenta: la prueba por terminar o terminada, el pago
vencido (gracia) y la solo lectura. Cada aviso sale una sola vez (Organization.billing_notice).
Lo corre a diario `python manage.py revisar_cobros`.
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from tasksManager.mail import send_template
from workspaces import plans
from workspaces.models import Membership, Organization, OrgRole

TRIAL_WARNING_DAYS = 3


def _notice(org, now):
    """(clave, asunto, título, texto) del aviso que corresponde hoy, o None."""
    state = plans.billing_state(org, now)
    plan = plans.PLANS.get(org.plan, plans.PLANS[plans.FREE]).name
    if state == plans.TRIAL and org.trial_ends_at - now <= timedelta(days=TRIAL_WARNING_DAYS):
        return (f'trial_ending:{org.trial_ends_at:%Y-%m-%d}', f'Tu prueba de {plan} termina pronto',
                f'Tu prueba del plan {plan} termina el {org.trial_ends_at:%d/%m}',
                f'Para seguir con todo lo de {plan}, elegí un plan en Configuración. Si no, {org.name} pasa al plan Gratis: no se borra nada, pero se aplican sus límites.')
    if state == plans.FREE_STATE and org.trial_ends_at and org.paid_until is None and org.plan != plans.FREE:
        return (f'trial_ended:{org.trial_ends_at:%Y-%m-%d}', 'Terminó tu prueba', f'{org.name} pasó al plan Gratis',
                'Terminó la prueba. No se borró nada; para volver a tener todo, elegí un plan en Configuración.')
    if state == plans.GRACE:
        until = org.paid_until + timedelta(days=plans.GRACE_DAYS)
        return (f'grace:{org.paid_until:%Y-%m-%d}', 'No pudimos cobrar tu plan', f'Venció el pago del plan {plan}',
                f'Todo sigue funcionando hasta el {until:%d/%m}. Después {org.name} queda en solo lectura hasta que se pague. Revisá el medio de pago en Mercado Pago o pagá desde Configuración.')
    if state == plans.READ_ONLY:
        return (f'read_only:{org.paid_until:%Y-%m-%d}', f'{org.name} quedó en solo lectura', f'{org.name} quedó en solo lectura',
                'Se puede ver todo, pero no crear ni editar. Para volver a editar, pagá el plan desde Configuración (o pasá al plan Gratis).')
    return None


def send_notices(now=None):
    now = now or timezone.now()
    sent = 0
    for org in Organization.objects.exclude(plan=plans.FREE).iterator():
        notice = _notice(org, now)
        if notice is None or org.billing_notice == notice[0]:
            continue
        key, subject, title, body = notice
        if not Organization.objects.filter(pk=org.pk).exclude(billing_notice=key).update(billing_notice=key):
            continue  # otro proceso ya lo mandó
        owners = Membership.objects.filter(organization=org, role=OrgRole.OWNER, user__is_active=True).select_related('user')
        for m in owners:
            send_template('billing_notice', m.user.email, subject, {
                'title': title, 'body': body, 'url': f'{settings.FRONTEND_URL}/configuracion/plan',
            })
        sent += 1
    return sent
