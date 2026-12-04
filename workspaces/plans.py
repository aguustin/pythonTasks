"""
Planes de suscripción y sus límites (aprobados el 2026-12-03).

Cada organización tiene un plan (`Organization.plan`). Los límites se controlan en el backend en el
momento de crear algo nuevo: si una organización ya supera un límite (por ejemplo, después de bajar
de plan), no se borra ni se oculta nada; solo se frena lo nuevo hasta que el uso vuelva a entrar.
El historial es una excepción visible: con un plan menor se ve solo el período del plan, pero no se
borra (la retención que borra es la de `retention_days`, que solo configura el plan Empresa).
"""
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

MB = 1024 * 1024
GB = 1024 * MB
UNLIMITED = None


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    price_usd: int
    members: int | None
    active_projects: int | None
    storage_bytes: int
    file_bytes: int | None  # None = el máximo general de adjuntos
    automations_per_project: int | None
    history_days: int | None
    features: frozenset


# Funciones por plan.
CUSTOM_FIELDS = 'custom_fields'      # campos personalizados y cronograma (dependencias)
IMPORT = 'import'                    # importar tareas por CSV
WEBHOOKS = 'webhooks'
GUESTS = 'guests'                    # invitados externos
TEAMS = 'teams'
WORKLOAD = 'workload'                # reporte de carga de trabajo
AUDIT = 'audit'
RETENTION = 'retention'              # configurar la retención de datos

FEATURE_LABELS = {
    CUSTOM_FIELDS: 'Campos personalizados y cronograma',
    IMPORT: 'Importar tareas desde CSV',
    WEBHOOKS: 'Webhooks',
    GUESTS: 'Invitados externos',
    TEAMS: 'Equipos',
    WORKLOAD: 'Reporte de carga de trabajo',
    AUDIT: 'Auditoría de la organización',
    RETENTION: 'Retención de datos configurable',
}

FREE, SHOP, TEAM, ENTERPRISE = 'free', 'shop', 'team', 'enterprise'

PLANS = {
    FREE: Plan(FREE, 'Gratis', 0, 3, 3, 200 * MB, 10 * MB, 0, 30, frozenset()),
    SHOP: Plan(SHOP, 'Comercio', 12, 10, UNLIMITED, 6 * GB, None, 6, 365,
               frozenset({CUSTOM_FIELDS, IMPORT})),
    TEAM: Plan(TEAM, 'Equipo', 29, 30, UNLIMITED, 25 * GB, None, UNLIMITED, 365,
               frozenset({CUSTOM_FIELDS, IMPORT, WEBHOOKS, GUESTS, TEAMS, WORKLOAD, AUDIT})),
    ENTERPRISE: Plan(ENTERPRISE, 'Empresa', 79, 100, UNLIMITED, 100 * GB, None, UNLIMITED, UNLIMITED,
                     frozenset({CUSTOM_FIELDS, IMPORT, WEBHOOKS, GUESTS, TEAMS, WORKLOAD, AUDIT, RETENTION})),
}
PLAN_CHOICES = [(p.code, p.name) for p in PLANS.values()]


def _cheapest_with(predicate):
    for p in PLANS.values():
        if predicate(p):
            return p
    return None


class PlanLimit(APIException):
    """403 con code='plan_limit' y el plan mínimo que lo permite, para que la UI ofrezca mejorar."""

    status_code = status.HTTP_403_FORBIDDEN
    default_code = 'plan_limit'

    def __init__(self, message, upgrade_to=None):
        detail = message + (f' Disponible desde el plan {upgrade_to.name}.' if upgrade_to else '')
        super().__init__(detail, 'plan_limit')


def default_plan():
    """Plan de una organización nueva (DEFAULT_ORG_PLAN; en los tests, Empresa)."""
    from django.conf import settings

    return getattr(settings, 'DEFAULT_ORG_PLAN', FREE)


# ── Estado de la cuenta (prueba, pago, gracia, solo lectura) ────────────────

GRACE_DAYS = 7
TRIAL, ACTIVE, GRACE, READ_ONLY, FREE_STATE = 'trial', 'active', 'grace', 'read_only', 'free'


def billing_state(organization, now=None):
    """
    - free: plan Gratis (o terminó la prueba / lo pagado después de cancelar).
    - trial: en la prueba gratis.
    - active: pagado al día, o plan asignado a mano (sin prueba ni pago).
    - grace: venció el pago hace menos de GRACE_DAYS: todo funciona, con aviso.
    - read_only: venció hace más: se ve todo, no se puede crear ni editar hasta pagar.
    """
    now = now or timezone.now()
    if organization.plan == FREE:
        return FREE_STATE
    if organization.paid_until is None:
        if organization.trial_ends_at is None:
            return ACTIVE
        return TRIAL if now < organization.trial_ends_at else FREE_STATE
    if now <= organization.paid_until:
        return ACTIVE
    if organization.cancel_at_period_end:
        return FREE_STATE
    if now <= organization.paid_until + timedelta(days=GRACE_DAYS):
        return GRACE
    return READ_ONLY


def plan_of(organization):
    """Plan efectivo: Gratis si terminó la prueba o lo pagado después de cancelar."""
    if billing_state(organization) == FREE_STATE:
        return PLANS[FREE]
    return PLANS.get(organization.plan, PLANS[FREE])


class ReadOnly(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = 'read_only'
    default_detail = ('La organización está en solo lectura porque venció el pago del plan. '
                      'Un propietario puede pagar desde Configuración para volver a editar.')


def require_writable(organization):
    if billing_state(organization) == READ_ONLY:
        raise ReadOnly()


# ── Funciones ────────────────────────────────────────────────────────────────

def has_feature(organization, feature):
    return feature in plan_of(organization).features


def require_feature(organization, feature):
    if not has_feature(organization, feature):
        raise PlanLimit(f'{FEATURE_LABELS[feature]}: no está incluido en tu plan.',
                        _cheapest_with(lambda p: feature in p.features))


# ── Uso ──────────────────────────────────────────────────────────────────────

def members_used(organization):
    from workspaces.models import Invitation, Membership

    now = timezone.now()
    members = Membership.objects.filter(organization=organization).count()
    pending = Invitation.objects.filter(
        organization=organization, accepted_at__isnull=True, revoked_at__isnull=True, expires_at__gt=now,
    ).count()
    return members, pending


def projects_used(organization):
    from boards.models import Board

    return Board.objects.filter(organization=organization, archived_at__isnull=True).count()


def storage_used(organization):
    from boards.models import Attachment

    return Attachment.objects.filter(task__board__organization=organization).aggregate(s=Sum('size'))['s'] or 0


# ── Controles (se llaman antes de crear) ─────────────────────────────────────

def check_invite(organization, role):
    """Al crear una invitación: integrantes + invitaciones pendientes no pueden pasar el tope."""
    from workspaces.models import OrgRole

    if role == OrgRole.GUEST:
        require_feature(organization, GUESTS)
    plan = plan_of(organization)
    members, pending = members_used(organization)
    if plan.members is not None and members + pending >= plan.members:
        extra = f' (contando {pending} invitación{"es" if pending != 1 else ""} pendiente{"s" if pending != 1 else ""})' if pending else ''
        raise PlanLimit(f'Tu plan permite hasta {plan.members} integrantes{extra}.',
                        _cheapest_with(lambda p: p.members is None or p.members > plan.members))


def check_join(organization, role):
    """Al aceptar una invitación: el tope se vuelve a mirar (puede haber cambiado de plan)."""
    from workspaces.models import Membership, OrgRole

    if role == OrgRole.GUEST:
        require_feature(organization, GUESTS)
    plan = plan_of(organization)
    if plan.members is not None and Membership.objects.filter(organization=organization).count() >= plan.members:
        raise PlanLimit('La organización llegó al máximo de integrantes de su plan. Avisale a quien te invitó.')


def check_role_change(organization, new_role):
    from workspaces.models import OrgRole

    if new_role == OrgRole.GUEST:
        require_feature(organization, GUESTS)


def check_new_project(organization):
    plan = plan_of(organization)
    if plan.active_projects is not None and projects_used(organization) >= plan.active_projects:
        raise PlanLimit(f'Tu plan permite hasta {plan.active_projects} proyectos activos. '
                        'Podés archivar uno que ya no uses.',
                        _cheapest_with(lambda p: p.active_projects is None))


def check_upload(organization, size):
    plan = plan_of(organization)
    if plan.file_bytes is not None and size > plan.file_bytes:
        raise PlanLimit(f'Tu plan permite archivos de hasta {plan.file_bytes // MB} MB.',
                        _cheapest_with(lambda p: p.file_bytes is None))
    if storage_used(organization) + size > plan.storage_bytes:
        raise PlanLimit(f'Se llenó el espacio para adjuntos de tu plan ({human_size(plan.storage_bytes)}). '
                        'Podés borrar adjuntos que ya no uses.',
                        _cheapest_with(lambda p: p.storage_bytes > plan.storage_bytes))


def check_new_automation(board):
    from boards.models import AutomationRule

    plan = plan_of(board.organization)
    limit = plan.automations_per_project
    if limit is None:
        return
    if limit == 0:
        raise PlanLimit('Las automatizaciones no están incluidas en tu plan.',
                        _cheapest_with(lambda p: p.automations_per_project != 0))
    if AutomationRule.objects.filter(board=board).count() >= limit:
        raise PlanLimit(f'Tu plan permite hasta {limit} automatizaciones por proyecto.',
                        _cheapest_with(lambda p: p.automations_per_project is None))


# ── Historial ────────────────────────────────────────────────────────────────

def history_cutoff(organization):
    """Desde cuándo se muestra el historial (None = todo)."""
    days = plan_of(organization).history_days
    return timezone.now() - timedelta(days=days) if days else None


def limit_history(qs, organization, field='created_at'):
    cutoff = history_cutoff(organization)
    return qs.filter(**{f'{field}__gte': cutoff}) if cutoff else qs


# ── Resumen para la pantalla "Plan y uso" ────────────────────────────────────

def account(organization):
    """Estado de la cuenta para mostrar avisos (prueba, gracia, solo lectura)."""
    paid = organization.paid_until
    return {
        'state': billing_state(organization),
        'subscribed_plan': PLANS.get(organization.plan, PLANS[FREE]).name,
        'trial_ends_at': organization.trial_ends_at if organization.paid_until is None else None,
        'paid_until': paid,
        'grace_until': paid + timedelta(days=GRACE_DAYS) if paid and not organization.cancel_at_period_end else None,
        'cancel_at_period_end': organization.cancel_at_period_end,
    }


def human_size(n):
    return f'{n / GB:.0f} GB' if n >= GB else f'{n / MB:.0f} MB'


def summary(organization):
    plan = plan_of(organization)
    members, pending = members_used(organization)
    return {
        'plan': {'code': plan.code, 'name': plan.name, 'price_usd': plan.price_usd},
        'account': account(organization),
        'usage': {
            'members': {'used': members, 'pending_invitations': pending, 'limit': plan.members},
            'active_projects': {'used': projects_used(organization), 'limit': plan.active_projects},
            'storage': {'used': storage_used(organization), 'limit': plan.storage_bytes},
        },
        'limits': {
            'file_bytes': plan.file_bytes,
            'automations_per_project': plan.automations_per_project,
            'history_days': plan.history_days,
        },
        'features': {f: f in plan.features for f in FEATURE_LABELS},
        'plans': [{
            'code': p.code, 'name': p.name, 'price_usd': p.price_usd, 'members': p.members,
            'active_projects': p.active_projects, 'storage_bytes': p.storage_bytes, 'file_bytes': p.file_bytes,
            'automations_per_project': p.automations_per_project, 'history_days': p.history_days,
            'features': sorted(p.features),
        } for p in PLANS.values()],
    }
