import secrets

from django.conf import settings
from django.db import models


def _token():
    return secrets.token_urlsafe(32)


class CalendarFeed(models.Model):
    """Enlace secreto del calendario personal (iCal). Quien tenga el enlace ve las fechas: se puede regenerar."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='calendar_feed')
    token = models.CharField(max_length=64, unique=True, default=_token)
    created_at = models.DateTimeField(auto_now=True)

    @property
    def url(self):
        return f'{settings.FRONTEND_URL}/ical/{self.token}.ics'


class Webhook(models.Model):
    """Webhook saliente de la organización: recibe por POST (firmado con HMAC) los eventos elegidos."""

    MAX_PER_ORG = 5
    MAX_FAILURES = 10  # seguidas: se pausa solo

    class Event(models.TextChoices):
        TASK_CREATED = 'task_created', 'Tarea creada'
        TASK_UPDATED = 'task_updated', 'Tarea editada'
        TASK_MOVED = 'task_moved', 'Tarea movida de columna'
        TASK_COMPLETED = 'task_completed', 'Tarea terminada'
        TASK_DELETED = 'task_deleted', 'Tarea eliminada'
        COMMENT_ADDED = 'comment_added', 'Comentario nuevo'

    organization = models.ForeignKey('workspaces.Organization', on_delete=models.CASCADE, related_name='webhooks')
    # Opcional: solo los eventos de este proyecto.
    board = models.ForeignKey('boards.Board', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    url = models.URLField(max_length=500)
    secret = models.CharField(max_length=64, default=_token)
    events = models.JSONField(default=list)
    enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    last_delivery_at = models.DateTimeField(null=True, blank=True)
    last_status = models.PositiveIntegerField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default='')
    failures = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['id']
