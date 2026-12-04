from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from integrations.feed import build_ics
from integrations.models import CalendarFeed, Webhook
from integrations.serializers import WebhookSerializer
from integrations.webhooks import ping
from workspaces import audit, plans
from workspaces.access import require_manager, require_membership
from workspaces.models import AuditEvent, Organization


class CalendarFeedView(APIView):
    """
    GET: el enlace de mi calendario (lo crea la primera vez). POST: regenerarlo (el anterior deja de
    funcionar). DELETE: desactivarlo.
    """

    def get(self, request):
        feed, _ = CalendarFeed.objects.get_or_create(user=request.user)
        return Response({'url': feed.url})

    def post(self, request):
        CalendarFeed.objects.filter(user=request.user).delete()
        return Response({'url': CalendarFeed.objects.create(user=request.user).url}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        CalendarFeed.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeedTokenThrottle(SimpleRateThrottle):
    """Por enlace (no por IP: muchos usuarios de Google Calendar comparten las mismas IPs)."""

    scope = 'calendar'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': view.kwargs.get('token', '')[:64]}


class PublicCalendarView(APIView):
    """GET /calendar/<token>.ics — sin sesión: el enlace secreto identifica a la persona."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [FeedTokenThrottle]

    def get(self, request, token):
        feed = get_object_or_404(CalendarFeed.objects.select_related('user'), token=token)
        if not feed.user.is_active:
            return HttpResponse(status=404)
        response = HttpResponse(build_ics(feed.user), content_type='text/calendar; charset=utf-8')
        response['Cache-Control'] = 'private, max-age=900'
        return response


class WebhookViewSet(viewsets.ModelViewSet):
    """Webhooks de la organización (propietarios y administradores). El secreto se ve solo al crearlo."""

    serializer_class = WebhookSerializer
    pagination_class = None
    http_method_names = ['get', 'post', 'patch', 'delete']

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        require_manager(require_membership(request.user, kwargs['org_pk']))

    def get_queryset(self):
        return Webhook.objects.filter(organization_id=self.kwargs['org_pk']).select_related('board')

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'org_id': int(self.kwargs['org_pk'])}

    def create(self, request, *args, **kwargs):
        org = Organization.objects.get(pk=kwargs['org_pk'])
        plans.require_writable(org)
        plans.require_feature(org, plans.WEBHOOKS)
        if Webhook.objects.filter(organization_id=kwargs['org_pk']).count() >= Webhook.MAX_PER_ORG:
            raise ValidationError(f'Una organización puede tener hasta {Webhook.MAX_PER_ORG} webhooks.')
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hook = serializer.save(organization_id=kwargs['org_pk'], created_by=request.user)
        audit.record(request, kwargs['org_pk'], AuditEvent.Verb.ORG_WEBHOOK_CREATED, target=hook.url, events=hook.events)
        return Response({**serializer.data, 'secret': hook.secret}, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        audit.record(self.request, instance.organization_id, AuditEvent.Verb.ORG_WEBHOOK_DELETED, target=instance.url)
        instance.delete()

    @action(detail=True, methods=['post'])
    def test(self, request, org_pk=None, pk=None):
        plans.require_feature(Organization.objects.get(pk=org_pk), plans.WEBHOOKS)
        hook = self.get_object()
        code, error = ping(hook)
        hook.refresh_from_db()
        return Response({'ok': code is not None and 200 <= code < 300, 'status': code, 'error': error,
                         'webhook': self.get_serializer(hook).data})
