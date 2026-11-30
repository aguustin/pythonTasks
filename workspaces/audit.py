"""
Auditoría de la organización (Etapa 3): quién hizo qué con las personas, el acceso y los proyectos.

A diferencia de la actividad de cada proyecto, estos eventos no se borran al borrar un proyecto o a
una persona: guardan una copia de los nombres (`actor_name`, `target`) y la IP. Los ven solo los
propietarios y administradores. La retención (Organization.retention_days) borra lo más viejo.
"""
from datetime import timedelta

from django.utils import timezone

from tasksManager.client_ip import client_ip
from workspaces.models import AuditEvent


def _name(user):
    return (getattr(user, 'full_name', '') or getattr(user, 'email', '') or '').strip()


def record(request, organization_id, verb, target='', **data):
    """Registra un evento. `request` puede ser None (procesos internos)."""
    user = getattr(request, 'user', None)
    actor = user if user is not None and user.is_authenticated else None
    return AuditEvent.objects.create(
        organization_id=organization_id, actor=actor, actor_name=_name(actor) if actor else '',
        verb=verb, target=str(target)[:200], data=data, ip=client_ip(request) if request is not None else None,
    )


def purge(organization):
    """
    Aplica la retención de la organización: borra la actividad de sus proyectos, los eventos de
    auditoría y los avisos más viejos que el plazo. Sin plazo (None) no borra nada.
    """
    from boards.models import Activity
    from notifications.models import Notification

    if not organization.retention_days:
        return 0
    cutoff = timezone.now() - timedelta(days=organization.retention_days)
    removed = Activity.objects.filter(board__organization=organization, created_at__lt=cutoff).delete()[0]
    removed += AuditEvent.objects.filter(organization=organization, created_at__lt=cutoff).delete()[0]
    removed += Notification.objects.filter(board__organization=organization, created_at__lt=cutoff).delete()[0]
    return removed
