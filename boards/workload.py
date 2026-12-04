"""
Carga del equipo: qué tiene abierto cada persona y para cuándo.

Alcance: tareas abiertas (no en una columna de terminadas) de los proyectos NO archivados que la
persona ve. Una tarea con varios responsables cuenta para cada uno. Franjas por vencimiento:
vencidas, esta semana (hasta el domingo), la próxima, más adelante y sin fecha.
"""
from collections import defaultdict
from datetime import timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from boards.access import visible_boards
from boards.models import Task
from workspaces import plans
from workspaces.access import require_membership
from workspaces.models import Membership, OrgRole, Team, TeamMember

BUCKETS = ('overdue', 'this_week', 'next_week', 'later', 'no_date')
DETAIL_LIMIT = 200


def _bucket(due, today, end_this, end_next):
    if due is None:
        return 'no_date'
    if due < today:
        return 'overdue'
    if due <= end_this:
        return 'this_week'
    if due <= end_next:
        return 'next_week'
    return 'later'


def _empty():
    return {**{b: 0 for b in BUCKETS}, 'total': 0, 'high': 0}


def _int_param(request, name):
    value = request.query_params.get(name)
    if value in (None, ''):
        return None
    if not value.isdigit():
        raise ValidationError({name: 'Debe ser un número.'})
    return int(value)


class WorkloadView(APIView):
    """
    GET /organizations/<org_pk>/workload/?board=&team=
      → {today, this_week_end, next_week_end, people: [{id, full_name, overdue, this_week, next_week, later,
         no_date, total, high}], unassigned, boards, teams}
      Integrantes (no invitados) sin tareas abiertas también aparecen, con todo en cero.
    GET ...&person=<id> (0 = sin responsable) → {tasks: [...]} el detalle de esa persona (hasta 200).
    """

    def get(self, request, org_pk):
        membership = require_membership(request.user, org_pk)
        plans.require_feature(membership.organization, plans.WORKLOAD)
        today = timezone.localdate()
        end_this = today + timedelta(days=6 - today.weekday())  # domingo
        end_next = end_this + timedelta(days=7)

        all_boards = visible_boards(request.user).filter(organization_id=org_pk, archived_at__isnull=True)
        boards = all_boards
        board = _int_param(request, 'board')
        if board is not None:
            if not all_boards.filter(pk=board).exists():
                raise ValidationError({'board': 'Proyecto inválido.'})
            boards = all_boards.filter(pk=board)
        teams = Team.objects.filter(organization_id=org_pk).order_by('name')
        team = _int_param(request, 'team')
        team_users = None
        if team is not None:
            if not teams.filter(pk=team).exists():
                raise ValidationError({'team': 'Equipo inválido.'})
            team_users = set(TeamMember.objects.filter(team_id=team).values_list('user_id', flat=True))

        open_tasks = Task.objects.filter(board__in=boards, column__is_done=False)

        person = _int_param(request, 'person')
        if person is not None:
            return Response({'tasks': self._detail(open_tasks, person, today, end_this, end_next)})

        rows = open_tasks.values_list('id', 'due_date', 'priority')
        info = {tid: (due, prio) for tid, due, prio in rows}
        people = defaultdict(_empty)
        assigned = set()
        for tid, uid in Task.assignees.through.objects.filter(task_id__in=info).values_list('task_id', 'user_id'):
            if team_users is not None and uid not in team_users:
                continue
            due, prio = info[tid]
            row = people[uid]
            row[_bucket(due, today, end_this, end_next)] += 1
            row['total'] += 1
            row['high'] += prio in ('high', 'urgent')
            assigned.add(tid)

        # Quién figura: integrantes (no invitados) de la organización, más quien tenga tareas.
        members = Membership.objects.filter(organization_id=org_pk).exclude(role=OrgRole.GUEST)
        if team_users is not None:
            members = members.filter(user_id__in=team_users)
        ids = set(people) | set(members.values_list('user_id', flat=True))
        names = {u.pk: u.full_name or u.email for u in User.objects.filter(pk__in=ids, is_active=True).only('id', 'full_name', 'email')}
        result = sorted(
            ({'id': uid, 'full_name': names[uid], **people.get(uid, _empty())} for uid in ids if uid in names),
            key=lambda p: (-p['overdue'], -p['total'], p['full_name'].lower()),
        )

        unassigned = _empty()
        if team_users is None:
            with_assignee = set(Task.assignees.through.objects.filter(task_id__in=info).values_list('task_id', flat=True))
            for tid, (due, prio) in info.items():
                if tid in with_assignee:
                    continue
                unassigned[_bucket(due, today, end_this, end_next)] += 1
                unassigned['total'] += 1
                unassigned['high'] += prio in ('high', 'urgent')

        return Response({
            'today': today.isoformat(),
            'this_week_end': end_this.isoformat(),
            'next_week_end': end_next.isoformat(),
            'people': result,
            'unassigned': unassigned,
            'boards': [{'id': b.pk, 'title': b.title} for b in all_boards.order_by('title')],
            'teams': [{'id': t.pk, 'name': t.name} for t in teams],
        })

    def _detail(self, open_tasks, person, today, end_this, end_next):
        qs = open_tasks.filter(assignees__isnull=True) if person == 0 else open_tasks.filter(assignees=person)
        tasks = (
            qs.select_related('board', 'column')
            .only('id', 'title', 'due_date', 'priority', 'board__id', 'board__title', 'board__color', 'column__name')
            .order_by('due_date', 'id')[:DETAIL_LIMIT]
        )
        # Sin fecha al final (order_by pone los NULL primero o último según la base).
        items = [{
            'id': t.pk, 'title': t.title, 'due_date': t.due_date.isoformat() if t.due_date else None,
            'priority': t.priority, 'column': t.column.name,
            'board': {'id': t.board.pk, 'title': t.board.title, 'color': t.board.color},
            'bucket': _bucket(t.due_date, today, end_this, end_next),
        } for t in tasks]
        return sorted(items, key=lambda t: (BUCKETS.index(t['bucket']), t['due_date'] or '', t['id']))
