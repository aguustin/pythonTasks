"""
Cliente mínimo de la API de Mercado Pago (suscripciones sin plan asociado: /preapproval).

Sin MP_ACCESS_TOKEN el cobro queda desactivado (`enabled()` es False) y la app funciona igual.
Con las credenciales de prueba (según la cuenta, empiezan con TEST- o APP_USR-) todo pasa en el sandbox.
"""
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid

from django.conf import settings

logger = logging.getLogger(__name__)


class MercadoPagoError(Exception):
    """Error de Mercado Pago. `reason` es su explicación (si la mandó), para mostrarla tal cual."""

    def __init__(self, message, reason=''):
        super().__init__(message)
        self.reason = reason


def enabled():
    return bool(settings.MP_ACCESS_TOKEN)


def _request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f'{settings.MP_API_URL}{path}', data=data, method=method, headers={
        'Authorization': f'Bearer {settings.MP_ACCESS_TOKEN}',
        'Content-Type': 'application/json',
        'X-Idempotency-Key': str(uuid.uuid4()),
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as res:  # noqa: S310 — URL fija de la API
            return json.loads(res.read() or b'{}')
    except urllib.error.HTTPError as e:
        detail = e.read()[:1000].decode(errors='replace')
        logger.warning('Mercado Pago %s %s → %s: %s', method, path, e.code, detail)
        reason = ''
        try:
            body = json.loads(detail)
            reason = str(body.get('message') or body.get('error') or '')[:300]
        except ValueError:
            pass
        raise MercadoPagoError(f'Mercado Pago respondió {e.code}.', reason) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise MercadoPagoError('No pudimos comunicarnos con Mercado Pago.') from e


def create_preapproval(*, reason, external_reference, payer_email, amount, months, back_url):
    """Crea la suscripción pendiente; devuelve el preapproval con `id` e `init_point` (checkout)."""
    return _request('POST', '/preapproval', {
        'reason': reason,
        'external_reference': external_reference,
        'payer_email': payer_email,
        'back_url': back_url,
        'status': 'pending',
        'auto_recurring': {
            'frequency': months,
            'frequency_type': 'months',
            'transaction_amount': float(amount),
            'currency_id': 'ARS',
        },
    })


def get_preapproval(preapproval_id):
    return _request('GET', f'/preapproval/{preapproval_id}')


def cancel_preapproval(preapproval_id):
    return _request('PUT', f'/preapproval/{preapproval_id}', {'status': 'cancelled'})


def update_amount(preapproval_id, amount):
    """Cambia el monto de los próximos cobros de la suscripción."""
    return _request('PUT', f'/preapproval/{preapproval_id}', {
        'auto_recurring': {'transaction_amount': float(amount), 'currency_id': 'ARS'},
    })


def get_authorized_payment(payment_id):
    return _request('GET', f'/authorized_payments/{payment_id}')


def valid_signature(x_signature, x_request_id, data_id):
    """
    Verifica la firma de la notificación (header x-signature "ts=…,v1=…"): HMAC-SHA256 con la
    clave secreta del webhook sobre "id:<data.id>;request-id:<x-request-id>;ts:<ts>;".
    """
    secret = settings.MP_WEBHOOK_SECRET
    if not secret or not x_signature:
        return False
    parts = dict(p.strip().split('=', 1) for p in x_signature.split(',') if '=' in p)
    ts, v1 = parts.get('ts'), parts.get('v1')
    if not ts or not v1:
        return False
    manifest = ''
    if data_id:
        manifest += f'id:{data_id.lower() if data_id.isalnum() else data_id};'
    if x_request_id:
        manifest += f'request-id:{x_request_id};'
    manifest += f'ts:{ts};'
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
