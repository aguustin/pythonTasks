import logging

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from billing import mercadopago as mp
from billing import services
from billing.models import Subscription, WebhookEvent
from workspaces.access import require_manager, require_membership, require_owner

logger = logging.getLogger(__name__)


class CheckoutSerializer(serializers.Serializer):
    plan = serializers.CharField()
    cycle = serializers.ChoiceField(choices=Subscription.Cycle.choices, default=Subscription.Cycle.MONTHLY)
    payer_email = serializers.EmailField(required=False)


class OrganizationBillingView(APIView):
    """
    GET  /organizations/<org_pk>/billing/ — suscripción y precios en pesos (propietarios y administradores).
    POST /organizations/<org_pk>/billing/ {plan, cycle, payer_email?} — inicia el pago (propietarios):
         devuelve `init_point`, el checkout de Mercado Pago.
    """

    def get(self, request, org_pk):
        membership = require_membership(request.user, org_pk)
        require_manager(membership)
        return Response(services.summary(membership.organization))

    def post(self, request, org_pk):
        membership = require_membership(request.user, org_pk)
        require_owner(membership)
        s = CheckoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        sub = services.start_checkout(
            membership.organization, request.user, s.validated_data['plan'], s.validated_data['cycle'],
            s.validated_data.get('payer_email') or request.user.email,
        )
        return Response({'init_point': sub.init_point, 'simulated': services.simulated(),
                         'subscription': services._sub(sub)}, status=201)


class BillingSyncView(APIView):
    """POST /organizations/<org_pk>/billing/sync/ — al volver del checkout: trae el estado de Mercado Pago."""

    def post(self, request, org_pk):
        membership = require_membership(request.user, org_pk)
        require_manager(membership)
        org = membership.organization
        for sub in org.subscriptions.filter(status__in=[Subscription.Status.PENDING, Subscription.Status.AUTHORIZED])[:3]:
            services.sync(sub, request)
        org.refresh_from_db()
        return Response(services.summary(org))


class BillingCancelView(APIView):
    """POST /organizations/<org_pk>/billing/cancel/ — cancela la suscripción activa (propietarios)."""

    def post(self, request, org_pk):
        membership = require_membership(request.user, org_pk)
        require_owner(membership)
        services.cancel(membership.organization, request)
        return Response(services.summary(membership.organization))


class MercadoPagoWebhookView(APIView):
    """
    POST /billing/mercadopago/webhook/ — notificaciones de Mercado Pago. Se verifica la firma
    (x-signature) y se consulta el recurso a la API: nunca se confía en el cuerpo recibido.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        data_id = request.query_params.get('data.id') or str((request.data.get('data') or {}).get('id') or '')
        topic = request.query_params.get('type') or request.data.get('type') or request.query_params.get('topic') or ''
        request_id = request.headers.get('x-request-id', '')
        if not mp.valid_signature(request.headers.get('x-signature', ''), request_id, data_id):
            return Response({'detail': 'Firma inválida.'}, status=401)
        key = request_id[:80] or f'{topic}:{data_id}:{timezone.now().timestamp()}'
        try:
            with transaction.atomic():
                event, _ = WebhookEvent.objects.get_or_create(request_id=key, defaults={
                    'topic': topic[:60], 'resource_id': data_id[:64], 'payload': request.data})
        except IntegrityError:  # llegó dos veces al mismo tiempo
            return Response({'ok': True, 'duplicate': True})
        if event.processed_at:
            return Response({'ok': True, 'duplicate': True})
        event.error = ''
        try:
            if topic == 'subscription_preapproval':
                sub = Subscription.objects.filter(mp_preapproval_id=data_id).first()
                if sub is not None:
                    services.apply_preapproval(sub, mp.get_preapproval(data_id))
            elif topic == 'subscription_authorized_payment':
                services.record_payment(data_id)
            event.processed_at = timezone.now()
        except mp.MercadoPagoError as e:
            event.error = str(e)[:300]
            event.save(update_fields=['processed_at', 'error'])
            return Response({'detail': 'Reintentar.'}, status=502)  # Mercado Pago reintenta
        event.save(update_fields=['processed_at', 'error'])
        return Response({'ok': True})
