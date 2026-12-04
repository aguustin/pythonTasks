"""
Webhooks salientes. Cada evento de la actividad de un proyecto (crear, editar, mover, terminar,
borrar una tarea, comentar) se envía por POST en JSON a los webhooks de la organización que lo pidan.

- Firma: `X-Velatrix-Signature: sha256=<HMAC-SHA256 del cuerpo con el secreto>`.
- Se envía en segundo plano, después del commit, sin seguir redirecciones y con 5 s de espera.
- Seguridad (SSRF): solo https (http solo con DEBUG) y nunca a direcciones privadas, locales o
  reservadas; se verifica al guardar y otra vez al enviar (resolviendo el nombre).
- Tras 10 fallas seguidas el webhook se pausa solo.
- El cuerpo lleva nombres, no emails.
"""
import hashlib
import hmac
import ipaddress
import json
import socket
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from workspaces import plans
from integrations.models import Webhook
from tasksManager.mail import run_later

TIMEOUT = 5
USER_AGENT = 'Velatrix-Webhooks/1.0'


class UnsafeURL(ValueError):
    pass


def _ip_allowed(ip):
    addr = ipaddress.ip_address(ip)
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
                or addr.is_multicast or addr.is_unspecified)


def check_url(url, resolve=True):
    """Lanza UnsafeURL si la dirección no es aceptable para un webhook."""
    parts = urlsplit(url)
    allowed = ('https', 'http') if settings.DEBUG else ('https',)
    if parts.scheme not in allowed:
        raise UnsafeURL('La dirección tiene que empezar con https://.')
    if parts.username or parts.password:
        raise UnsafeURL('La dirección no puede llevar usuario ni contraseña.')
    host = parts.hostname or ''
    if not host or host == 'localhost' or host.endswith('.localhost') or host.endswith('.local'):
        raise UnsafeURL('La dirección tiene que ser pública.')
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None and not _ip_allowed(host):
        raise UnsafeURL('La dirección tiene que ser pública.')
    if resolve and literal is None:
        try:
            infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == 'https' else 80), proto=socket.IPPROTO_TCP)
        except socket.gaierror:
            raise UnsafeURL('No se encontró ese dominio.') from None
        if not infos or not all(_ip_allowed(info[4][0]) for info in infos):
            raise UnsafeURL('La dirección tiene que ser pública.')


def sign(secret, body):
    return 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _post(webhook, payload):
    """Envía y devuelve (status, error). No lanza excepciones."""
    body = json.dumps(payload, ensure_ascii=False, default=str).encode('utf-8')
    try:
        check_url(webhook.url)
    except UnsafeURL as exc:
        return None, str(exc)
    request = urllib.request.Request(webhook.url, data=body, method='POST', headers={
        'Content-Type': 'application/json; charset=utf-8',
        'User-Agent': USER_AGENT,
        'X-Velatrix-Event': payload['event'],
        'X-Velatrix-Delivery': payload['id'],
        'X-Velatrix-Signature': sign(webhook.secret, body),
    })
    try:
        with _opener.open(request, timeout=TIMEOUT) as response:
            return response.status, ''
    except urllib.error.HTTPError as exc:
        return exc.code, f'Respondió {exc.code}.'
    except Exception as exc:  # noqa: BLE001 — cualquier falla de red cuenta como falla de entrega
        return None, (str(getattr(exc, 'reason', exc)) or exc.__class__.__name__)[:300]


def deliver(webhook_id, payload):
    """Entrega y registra el resultado (pausa el webhook tras muchas fallas seguidas)."""
    webhook = Webhook.objects.filter(pk=webhook_id, enabled=True).first()
    if webhook is None:
        return None
    status, error = _post(webhook, payload)
    ok = status is not None and 200 <= status < 300
    updates = {'last_delivery_at': timezone.now(), 'last_status': status, 'last_error': '' if ok else error[:300]}
    if ok:
        updates['failures'] = 0
    else:
        updates['failures'] = F('failures') + 1
    Webhook.objects.filter(pk=webhook.pk).update(**updates)
    if not ok:
        Webhook.objects.filter(pk=webhook.pk, failures__gte=Webhook.MAX_FAILURES).update(enabled=False)
    return status


def _payload(event, activity, board, task):
    return {
        'id': str(uuid.uuid4()),
        'event': event,
        'created_at': timezone.now().isoformat(),
        'organization': {'id': board.organization_id},
        'project': {'id': board.pk, 'title': board.title, 'url': f'{settings.FRONTEND_URL}/proyectos/{board.pk}'},
        'task': None if task is None else {
            'id': task.pk, 'title': task.title, 'priority': task.priority,
            'due_date': task.due_date.isoformat() if task.due_date else None,
            'column': task.column.name if task.column_id else None,
            'done': bool(task.column_id and task.column.is_done),
            'parent': task.parent_id,
            'url': f'{settings.FRONTEND_URL}/proyectos/{board.pk}?tarea={task.pk}',
        },
        'actor': None if activity.actor is None else {'id': activity.actor.pk, 'name': activity.actor.full_name},
        'data': activity.data,
    }


VERB_EVENTS = {
    'task_created': ['task_created'],
    'task_updated': ['task_updated'],
    'task_moved': ['task_moved'],
    'task_deleted': ['task_deleted'],
    'comment_added': ['comment_added'],
}


def dispatch(activity):
    """Llamado al registrar actividad: arma el cuerpo ahora y lo envía después del commit."""
    events = VERB_EVENTS.get(activity.verb)
    if not events:
        return
    board = activity.board
    hooks = Webhook.objects.filter(organization_id=board.organization_id, enabled=True)
    # Sin webhooks en el plan (p. ej. después de bajar) no se envía nada, pero no se borran.
    if not hooks.exists() or not plans.has_feature(board.organization, plans.WEBHOOKS):
        return
    task = activity.task
    if activity.verb == 'task_moved' and task is not None and task.column.is_done:
        events = [*events, 'task_completed']
    for hook in hooks:
        if hook.board_id and hook.board_id != board.pk:
            continue
        for event in events:
            if event in hook.events:
                run_later(deliver, hook.pk, _payload(event, activity, board, task))


def ping(webhook):
    """Envío de prueba (en el momento). Devuelve (status, error)."""
    status, error = _post(webhook, {
        'id': str(uuid.uuid4()), 'event': 'ping', 'created_at': timezone.now().isoformat(),
        'organization': {'id': webhook.organization_id}, 'message': 'Prueba de Velatrix One · Projects',
    })
    ok = status is not None and 200 <= status < 300
    Webhook.objects.filter(pk=webhook.pk).update(
        last_delivery_at=timezone.now(), last_status=status, last_error='' if ok else error[:300],
        **({'failures': 0} if ok else {}),
    )
    return status, error
