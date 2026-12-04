from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from workspaces import audit, plans
from workspaces.access import can_manage_member, require_manager, require_membership, require_owner
from workspaces.models import AuditEvent, Invitation, Membership, Organization, OrgRole
from workspaces.serializers import (
    AuditEventSerializer,
    InvitationPublicSerializer,
    InvitationSerializer,
    MembershipSerializer,
    OrganizationSerializer,
)
from workspaces.services import (
    accept_invitation,
    change_role,
    create_organization,
    remove_membership,
    send_invitation_email,
)


class OrganizationViewSet(viewsets.ModelViewSet):
    """Organizaciones de las que el usuario es miembro."""

    serializer_class = OrganizationSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        my_role = Membership.objects.filter(organization=OuterRef('pk'), user=user).values('role')[:1]
        members = (
            Membership.objects.filter(organization=OuterRef('pk'))
            .values('organization')
            .annotate(c=Count('id'))
            .values('c')
        )
        return (
            Organization.objects.filter(memberships__user=user)
            .annotate(my_role=Subquery(my_role), members_count=Subquery(members))
            .distinct()
        )

    def perform_create(self, serializer):
        org = create_organization(self.request.user, serializer.validated_data['name'])
        audit.record(self.request, org.pk, AuditEvent.Verb.ORG_CREATED, target=org.name)
        serializer.instance = self.get_queryset().get(pk=org.pk)

    @action(detail=True, methods=['get'])
    def plan(self, request, pk=None):
        """GET /organizations/<pk>/plan/ — plan, uso y límites (propietarios y administradores)."""
        membership = require_membership(request.user, pk)
        require_manager(membership)
        return Response(plans.summary(membership.organization))

    def perform_update(self, serializer):
        membership = require_membership(self.request.user, serializer.instance.pk)
        require_manager(membership)
        if 'retention_days' in serializer.validated_data and membership.role != OrgRole.OWNER:
            raise PermissionDenied('Solo un propietario puede cambiar la retención de datos.')
        if 'retention_days' in serializer.validated_data:
            plans.require_feature(serializer.instance, plans.RETENTION)
        before = {f: getattr(serializer.instance, f) for f in ('name', 'project_creation', 'retention_days')}
        org = serializer.save()
        changes = {f: {'from': before[f], 'to': getattr(org, f)} for f in before if before[f] != getattr(org, f)}
        if changes:
            audit.record(self.request, org.pk, AuditEvent.Verb.ORG_UPDATED, target=org.name, changes=changes)
        if 'retention_days' in changes:
            audit.purge(org)

    def perform_destroy(self, instance):
        require_owner(require_membership(self.request.user, instance.pk))
        instance.delete()

    @action(detail=True, methods=['post'])
    def leave(self, request, pk=None):
        membership = require_membership(request.user, pk)
        remove_membership(membership)
        audit.record(request, membership.organization_id, AuditEvent.Verb.MEMBER_LEFT, target=audit._name(request.user))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembershipViewSet(
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Miembros de una organización: /organizations/{org_pk}/members/"""

    serializer_class = MembershipSerializer
    pagination_class = None
    http_method_names = ['get', 'patch', 'delete']

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.my_membership = require_membership(request.user, kwargs['org_pk'])

    def get_queryset(self):
        # Un invitado no ve la lista de integrantes (solo a la gente de sus proyectos, vía cada proyecto).
        if self.my_membership.is_guest:
            raise PermissionDenied('Las personas invitadas no ven la lista de integrantes.')
        return Membership.objects.filter(organization_id=self.kwargs['org_pk']).select_related('user')

    def _check_can_manage(self, target):
        require_manager(self.my_membership)
        if not can_manage_member(self.my_membership, target):
            raise PermissionDenied('No tenés permiso para gestionar a este integrante.')

    def perform_update(self, serializer):
        target = serializer.instance
        self._check_can_manage(target)
        new_role = serializer.validated_data.get('role', target.role)
        if new_role == OrgRole.OWNER and self.my_membership.role != OrgRole.OWNER:
            raise PermissionDenied('Solo un propietario puede nombrar a otro propietario.')
        if new_role != target.role:
            plans.check_role_change(target.organization, new_role)
        old_role = target.role
        change_role(target, new_role)
        if old_role != new_role:
            audit.record(self.request, target.organization_id, AuditEvent.Verb.MEMBER_ROLE_CHANGED,
                         target=audit._name(target.user), **{'from': old_role, 'to': new_role})
            # Si perdió acceso a algún proyecto (p. ej. pasó a invitado), deja de ser responsable ahí (D18).
            from boards.services import prune_org_assignees
            prune_org_assignees(target.organization_id, self.request.user)

    def perform_destroy(self, instance):
        self._check_can_manage(instance)
        remove_membership(instance)
        audit.record(self.request, instance.organization_id, AuditEvent.Verb.MEMBER_REMOVED,
                     target=audit._name(instance.user), role=instance.role)

    @action(detail=True, methods=['get'])
    def impact(self, request, org_pk=None, pk=None):
        """
        Vista previa (no cambia nada) de ?role=<rol> o ?remove=true: en qué proyectos
        la persona dejaría de ser responsable de tareas por perder el acceso (D18).
        """
        from boards.services import org_access_impact

        target = self.get_object()
        self._check_can_manage(target)
        if request.query_params.get('remove') == 'true':
            new_role = None
        else:
            new_role = request.query_params.get('role')
            if new_role not in OrgRole.values:
                raise ValidationError({'role': 'Indicá un rol válido o remove=true.'})
        projects = org_access_impact(target.organization_id, target.user_id, new_role)
        return Response({'projects': projects, 'tasks': sum(p['tasks'] for p in projects)})


class InvitationViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Invitaciones de una organización (solo propietarios y administradores)."""

    serializer_class = InvitationSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.my_membership = require_membership(request.user, kwargs['org_pk'])
        require_manager(self.my_membership)

    def get_queryset(self):
        qs = Invitation.objects.filter(organization_id=self.kwargs['org_pk']).select_related(
            'created_by', 'accepted_by'
        )
        if self.request.query_params.get('status') == 'pending':
            qs = qs.filter(accepted_at__isnull=True, revoked_at__isnull=True, expires_at__gt=timezone.now())
        return qs

    def perform_create(self, serializer):
        email = serializer.validated_data.get('email')
        org_id = self.kwargs['org_pk']
        if email and Membership.objects.filter(organization_id=org_id, user__email__iexact=email).exists():
            raise ValidationError({'email': 'Esa persona ya es integrante de la organización.'})
        plans.require_writable(Organization.objects.get(pk=org_id))
        plans.check_invite(Organization.objects.get(pk=org_id), serializer.validated_data.get('role', OrgRole.MEMBER))
        invitation = serializer.save(organization_id=org_id, created_by=self.request.user)
        audit.record(self.request, org_id, AuditEvent.Verb.INVITATION_CREATED,
                     target=invitation.email or 'link abierto', role=invitation.role)
        self.email_sent = send_invitation_email(invitation) if invitation.email else None

    def create(self, request, *args, **kwargs):
        """Agrega `email_sent` (true/false; null si la invitación no tiene email)."""
        response = super().create(request, *args, **kwargs)
        response.data['email_sent'] = self.email_sent
        return response

    def perform_destroy(self, instance):
        """No se borra: se revoca para que quede el historial."""
        if instance.is_usable:
            instance.revoked_at = timezone.now()
            instance.save(update_fields=['revoked_at'])
            audit.record(self.request, instance.organization_id, AuditEvent.Verb.INVITATION_REVOKED,
                         target=instance.email or 'link abierto', role=instance.role)


class PublicInvitationView(APIView):
    """GET (sin sesión): datos de la invitación. POST con sesión: aceptarla."""

    throttle_scope = 'invitation'

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return super().get_permissions()

    def get(self, request, token):
        invitation = get_object_or_404(
            Invitation.objects.select_related('organization', 'created_by'), token=token
        )
        return Response(InvitationPublicSerializer(invitation).data)

    def post(self, request, token):
        membership = accept_invitation(token, request.user)
        org = membership.organization
        audit.record(request, org.pk, AuditEvent.Verb.MEMBER_JOINED, target=audit._name(request.user), role=membership.role)
        return Response(
            {'organization': {'id': org.id, 'name': org.name}, 'role': membership.role},
            status=status.HTTP_201_CREATED,
        )


class AuditListView(generics.ListAPIView):
    """
    GET /organizations/<org_pk>/audit/ — eventos de auditoría (propietarios y administradores).
    Filtros: ?category=org|member|invitation|team|project, ?actor=<id>, ?q=texto (sobre el objeto).
    Antes de listar aplica la retención de la organización (no hace falta un proceso programado).
    """

    serializer_class = AuditEventSerializer

    def get_queryset(self):
        membership = require_membership(self.request.user, self.kwargs['org_pk'])
        require_manager(membership)
        plans.require_feature(membership.organization, plans.AUDIT)
        audit.purge(membership.organization)
        qs = AuditEvent.objects.filter(organization_id=self.kwargs['org_pk']).select_related('actor')
        params = self.request.query_params
        category = params.get('category')
        if category in ('org', 'member', 'invitation', 'team', 'project'):
            qs = qs.filter(verb__startswith=f'{category}_')
        actor = params.get('actor')
        if actor and actor.isdigit():
            qs = qs.filter(actor_id=int(actor))
        q = (params.get('q') or '').strip()
        if q:
            qs = qs.filter(Q(target__icontains=q) | Q(actor_name__icontains=q))
        return qs
