"""
Automatizaciones del proyecto (Etapa 3): reglas "cuando pasa X, hacer Y" que define el líder.

Disparadores: se crea una tarea, o una tarea pasa a una columna.
Acciones: avisar (a una persona, a los responsables o a los líderes), asignar a alguien, cambiar
la prioridad, agregar una etiqueta o poner vencimiento a N días.
Ninguna acción mueve tareas, así que una regla nunca dispara a otra (no hay cadenas ni bucles).
Lo que hace una regla queda en la actividad a nombre de quien la disparó, marcado como automático.
"""
from datetime import timedelta

from django.utils import timezone

from boards.access import board_role
from boards.models import Activity, AutomationRule, BoardMember, BoardRole, Priority

PRIORITY_NAMES = dict(Priority.choices)


def describe(rule):
    """La regla en una frase (para la actividad y los avisos)."""
    when = (f'al pasar a «{rule.column.name}»' if rule.trigger == AutomationRule.Trigger.TASK_MOVED and rule.column
            else 'al crearse')
    action = {
        AutomationRule.Action.NOTIFY: 'aviso',
        AutomationRule.Action.ASSIGN: f'asignar a {rule.user.full_name if rule.user else "alguien"}',
        AutomationRule.Action.SET_PRIORITY: f'prioridad {PRIORITY_NAMES.get(rule.priority, rule.priority).lower()}',
        AutomationRule.Action.ADD_LABEL: f'etiqueta «{rule.label.name if rule.label else ""}»',
        AutomationRule.Action.SET_DUE: f'vence en {rule.days} {"día" if rule.days == 1 else "días"} (si no tenía fecha)',
    }[rule.action]
    return f'{when}: {action}'


def _leaders(board):
    from workspaces.models import ORG_MANAGER_ROLES, Membership

    explicit = [m.user for m in BoardMember.objects.filter(board=board, role=BoardRole.ADMIN).select_related('user')]
    if explicit:
        return explicit
    # Sin líderes explícitos, los propietarios y administradores de la organización.
    return [m.user for m in Membership.objects.filter(organization_id=board.organization_id, role__in=ORG_MANAGER_ROLES).select_related('user')]


def _apply(rule, task, actor):
    """Aplica una regla. Devuelve los campos que cambió (o [] si no hizo nada)."""
    from notifications import services as notify

    A = AutomationRule.Action
    if rule.action == A.NOTIFY:
        if rule.audience == AutomationRule.Audience.ASSIGNEES:
            people = list(task.assignees.all())
        elif rule.audience == AutomationRule.Audience.LEADERS:
            people = _leaders(task.board)
        else:
            people = [rule.user] if rule.user else []
        what = (f'pasó a «{rule.column.name}»' if rule.trigger == AutomationRule.Trigger.TASK_MOVED and rule.column
                else 'se creó')
        notify.notify_automation(task, people, actor, what)
        return []
    if rule.action == A.ASSIGN:
        user = rule.user
        # Solo si sigue teniendo acceso (D18) y todavía no es responsable.
        if not user or board_role(user, task.board) is None or task.assignees.filter(pk=user.pk).exists():
            return []
        task.assignees.add(user)
        notify.notify_assigned(task, [user], actor)
        return ['assignees']
    if rule.action == A.SET_PRIORITY:
        if task.priority == rule.priority:
            return []
        task.priority = rule.priority
        task.save(update_fields=['priority', 'updated_at'])
        return ['priority']
    if rule.action == A.ADD_LABEL:
        if not rule.label or task.labels.filter(pk=rule.label_id).exists():
            return []
        task.labels.add(rule.label)
        return ['labels']
    if rule.action == A.SET_DUE:
        # Solo a las que no tienen fecha: nunca pisa un vencimiento que alguien eligió.
        if task.due_date is not None:
            return []
        due = timezone.localdate() + timedelta(days=rule.days or 0)
        task.due_date = due
        fields = ['due_date', 'updated_at']
        if task.start_date and task.start_date > due:
            task.start_date = None  # el inicio nunca queda después del vencimiento
            fields.append('start_date')
        task.save(update_fields=fields)
        return [f for f in fields if f != 'updated_at']
    return []


def run(task, actor, trigger, column=None):
    """Corre las reglas activas del proyecto para este evento. Nunca falla la operación original."""
    from boards.services import log

    rules = AutomationRule.objects.filter(board_id=task.board_id, enabled=True, trigger=trigger)
    if trigger == AutomationRule.Trigger.TASK_MOVED:
        rules = rules.filter(column=column)
    for rule in rules.select_related('column', 'user', 'label').order_by('id'):
        changed = _apply(rule, task, actor)
        if changed:
            log(task.board, actor, Activity.Verb.TASK_UPDATED, task=task, title=task.title,
                fields=changed, automation=describe(rule))
