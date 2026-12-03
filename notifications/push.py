"""
Avisos push (Web Push con claves VAPID). Se mandan después de guardar el aviso en la app, en un
hilo aparte para no demorar la respuesta. Si las claves no están configuradas, no se manda nada.

Seguridad:
- El servidor hace un pedido a la dirección (endpoint) que da el navegador: solo se aceptan los
  servicios push conocidos y por HTTPS (evita que se use para llegar a servidores internos).
- El contenido viaja cifrado para el dispositivo. Solo se manda a quien ya tiene el aviso en la
  app (las reglas de acceso son las de notifications.services).
"""
import json
import logging
import threading
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

PUSH_HOSTS = (
    'fcm.googleapis.com',          # Chrome, Edge (Android), Brave, Opera
    'updates.push.services.mozilla.com',
    '.notify.windows.com',         # Edge en Windows
    '.push.apple.com',             # Safari (macOS / iPhone con la app instalada)
)

# No se manda push de "vence mañana": se genera al abrir la app (ya la está mirando).
PUSH_VERBS = {'assigned', 'commented', 'mentioned', 'completed', 'automation'}


def enabled():
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def valid_endpoint(url):
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or '').lower()
    if parsed.scheme != 'https' or not host or parsed.port not in (None, 443):
        return False
    return any(host == h.lstrip('.') or (h.startswith('.') and host.endswith(h)) for h in PUSH_HOSTS)


def _name(user):
    return (user.full_name or '').split(' ')[0] if user else ''


def message(n):
    """Título, texto y enlace del aviso (en castellano, como en la app)."""
    title = n.data.get('title', '')
    who = _name(n.actor) or 'Alguien'
    head = {
        'assigned': f'{who} te asignó una tarea',
        'commented': f'{who} comentó',
        'mentioned': f'{who} te mencionó',
        'completed': f'{who} terminó una tarea',
        'automation': 'Aviso automático',
    }.get(n.verb, 'Projects')
    body = title
    if n.verb in ('commented', 'mentioned') and n.data.get('excerpt'):
        body = f'{title}: {n.data["excerpt"]}'
    elif n.verb == 'automation' and n.data.get('what'):
        body = n.data['what']
    url = f'/proyectos/{n.board_id}' + (f'?tarea={n.task_id}' if n.task_id else '')
    return {'title': head, 'body': body[:180], 'url': url, 'tag': f'vx-{n.pk}'}


def _send(sub_ids_and_payloads):
    from django.db import connection
    from pywebpush import WebPushException, webpush

    from notifications.models import PushSubscription

    try:
        _deliver(sub_ids_and_payloads, webpush, WebPushException, PushSubscription)
    finally:
        connection.close()  # el hilo abrió su propia conexión


def _deliver(sub_ids_and_payloads, webpush, WebPushException, PushSubscription):
    claims = {'sub': settings.VAPID_SUBJECT}
    for sub_id, payload in sub_ids_and_payloads:
        sub = PushSubscription.objects.filter(pk=sub_id).first()
        if sub is None:
            continue
        try:
            webpush(
                subscription_info={'endpoint': sub.endpoint, 'keys': {'p256dh': sub.p256dh, 'auth': sub.auth}},
                data=json.dumps(payload),
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims=dict(claims),
                ttl=60 * 60 * 24,
                timeout=6,
            )
            PushSubscription.objects.filter(pk=sub.pk).update(last_success_at=timezone.now())
        except WebPushException as exc:
            status = getattr(exc.response, 'status_code', None)
            if status in (404, 410):  # el dispositivo se dio de baja
                PushSubscription.objects.filter(pk=sub.pk).delete()
            else:
                logger.warning('Push falló (%s) para la suscripción %s', status, sub.pk)
        except Exception:  # red, timeout: no debe romper nada
            logger.warning('Push falló para la suscripción %s', sub.pk, exc_info=True)


def queue(notifications):
    """Programa el envío de los avisos (al confirmar la transacción)."""
    if not enabled():
        return
    items = [n for n in notifications if n.verb in PUSH_VERBS]
    if not items:
        return

    def run():
        from notifications.models import PushSubscription

        jobs = []
        recipients = {n.recipient_id for n in items}
        subs = PushSubscription.objects.filter(user_id__in=recipients, user__is_active=True).select_related('user')
        by_user = {}
        for s in subs:
            if s.session_version == s.user.session_version:  # sesiones cerradas → sin push
                by_user.setdefault(s.user_id, []).append(s.pk)
        for n in items:
            payload = message(n)
            jobs += [(sid, payload) for sid in by_user.get(n.recipient_id, [])]
        if jobs:
            if getattr(settings, 'PUSH_SYNC', False):  # tests
                _send(jobs)
            else:
                threading.Thread(target=_send, args=(jobs,), daemon=True).start()

    transaction.on_commit(run)
