"""
Equipos de la organización: grupos de integrantes para dar acceso a proyectos de una vez.
Los ven los integrantes (no los invitados); los gestionan propietarios y administradores.
Si alguien sale de un equipo (o se borra el equipo) y por eso pierde el acceso a un proyecto,
deja de ser responsable de esas tareas (D18).
"""
from django.db import IntegrityError, transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.serializers import UserPublicSerializer
from workspaces.access import require_manager, require_membership
from workspaces import audit, plans
from workspaces.models import AuditEvent, Membership, Team, TeamMember


class TeamSerializer(serializers.ModelSerializer):
    members = serializers.SerializerMethodField()
    projects = serializers.SerializerMethodField()

    class Meta:
        model = Team
        fields = ['id', 'name', 'members', 'projects', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_members(self, team):
        return UserPublicSerializer([m.user for m in team.members.all()], many=True).data

    def get_projects(self, team):
        # Solo los proyectos que quien mira ve: un equipo no revela títulos de proyectos privados.
        visible = self.context.get('visible_board_ids')
        if visible is None:
            from boards.access import visible_boards
            request = self.context['request']
            visible = set(visible_boards(request.user).filter(organization_id=team.organization_id).values_list('id', flat=True))
            self.context['visible_board_ids'] = visible
        return [{'id': a.board_id, 'title': a.board.title, 'role': a.role}
                for a in team.board_access.all() if a.board_id in visible]

    def validate_name(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Poné un nombre para el equipo.')
        clash = Team.objects.filter(organization_id=self.context['org_id'], name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError('Ya hay un equipo con ese nombre.')
        return value


def _prune(org_id, actor):
    from boards.services import prune_org_assignees
    prune_org_assignees(org_id, actor)


class TeamViewSet(viewsets.ModelViewSet):
    """
    GET/POST /organizations/<org_pk>/teams/ · PATCH/DELETE /organizations/<org_pk>/teams/<id>/
    POST /organizations/<org_pk>/teams/<id>/members/ {user_id} · DELETE …/members/<user_id>/
    """

    serializer_class = TeamSerializer
    pagination_class = None
    http_method_names = ['get', 'post', 'patch', 'delete']

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.membership = require_membership(request.user, kwargs['org_pk'])
        if self.membership.is_guest:
            raise PermissionDenied('Las personas invitadas no ven los equipos de la organización.')
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            require_manager(self.membership)

    def get_queryset(self):
        return (
            Team.objects.filter(organization_id=self.kwargs['org_pk'])
            .prefetch_related('members__user', 'board_access__board')
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'org_id': self.kwargs['org_pk']}

    def perform_create(self, serializer):
        plans.require_writable(self.membership.organization)
        plans.require_feature(self.membership.organization, plans.TEAMS)
        team = serializer.save(organization_id=self.kwargs['org_pk'])
        audit.record(self.request, self.kwargs['org_pk'], AuditEvent.Verb.TEAM_CREATED, target=team.name)

    def perform_update(self, serializer):
        old = serializer.instance.name
        team = serializer.save()
        if team.name != old:
            audit.record(self.request, self.kwargs['org_pk'], AuditEvent.Verb.TEAM_RENAMED, target=team.name, **{'from': old})

    @transaction.atomic
    def perform_destroy(self, instance):
        name = instance.name
        instance.delete()
        audit.record(self.request, self.kwargs['org_pk'], AuditEvent.Verb.TEAM_DELETED, target=name)
        _prune(self.kwargs['org_pk'], self.request.user)

    @action(detail=True, methods=['post'], url_path='members')
    def add_member(self, request, org_pk=None, pk=None):
        team = self.get_object()
        user_id = request.data.get('user_id')
        member = Membership.objects.filter(organization_id=org_pk, user_id=user_id).select_related('user').first()
        if member is None:
            raise ValidationError({'user_id': 'La persona no es integrante de la organización.'})
        try:
            with transaction.atomic():
                TeamMember.objects.create(team=team, user=member.user)
            audit.record(request, org_pk, AuditEvent.Verb.TEAM_MEMBER_ADDED, target=team.name, person=audit._name(member.user))
        except IntegrityError:
            pass  # ya estaba
        return Response(self.get_serializer(self.get_queryset().get(pk=team.pk)).data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def remove_member(self, request, org_pk=None, pk=None, user_id=None):
        team = self.get_object()
        row = TeamMember.objects.filter(team=team, user_id=user_id).select_related('user').first()
        if row is None:
            raise NotFound('Esa persona no está en el equipo.')
        person = audit._name(row.user)
        row.delete()
        audit.record(request, org_pk, AuditEvent.Verb.TEAM_MEMBER_REMOVED, target=team.name, person=person)
        _prune(org_pk, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
