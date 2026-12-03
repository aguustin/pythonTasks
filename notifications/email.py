"""
Avisos por email. Dos tipos:
- Al momento: solo "te asignó" y "te mencionó" (lo que pide acción). Comentarios, tareas
  terminadas y automatizaciones quedan en la app y en push, para no llenar la casilla.
- Resumen diario: tareas vencidas y que vencen hoy, más los avisos sin leer de las últimas 24 h.
  Lo manda `python manage.py enviar_resumen_diario` (cron, una vez por día).

Ambos se pueden apagar desde el perfil. Sin proveedor de correo configurado, se escriben en la consola.
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from tasksManager.mail import send_template, send_template_later

EMAIL_VERBS = {'assigned', 'mentioned'}


def _task_url(board_id, task_id):
    return f'{settings.FRONTEND_URL}/proyectos/{board_id}' + (f'?tarea={task_id}' if task_id else '')


def queue(notifications):
    """Programa el email de los avisos que lo ameritan (después del commit)."""
    from notifications.push import message

    for n in notifications:
        user = n.recipient
        if n.verb not in EMAIL_VERBS or not user.is_active or not user.email_notify:
            continue
        msg = message(n)
        send_template_later('notification', user.email, f'{msg["title"]}: {n.data.get("title", "")}'[:150], {
            'name': user.get_short_name(),
            'head': msg['title'],
            'title': n.data.get('title', ''),
            'project': n.board.title,
            'excerpt': n.data.get('excerpt', ''),
            'url': _task_url(n.board_id, n.task_id),
        })


def digest_for(user, today=None):
    """Contenido del resumen o None si no hay nada que contar."""
    from boards.access import visible_boards
    from boards.models import Task
    from notifications.models import Notification

    today = today or timezone.localdate()
    boards = visible_boards(user).filter(archived_at__isnull=True)
    open_tasks = Task.objects.filter(
        board__in=boards, assignees=user, column__is_done=False, due_date__lte=today,
    ).select_related('board').order_by('due_date', 'id').distinct()
    rows = [{
        'title': t.title, 'project': t.board.title, 'due_date': t.due_date,
        'overdue': t.due_date < today, 'url': _task_url(t.board_id, t.pk),
    } for t in open_tasks[:30]]
    unread = Notification.objects.filter(
        recipient=user, read_at__isnull=True, board__in=boards,
        created_at__gte=timezone.now() - timedelta(days=1),
    ).count()
    if not rows and not unread:
        return None
    return {
        'name': user.get_short_name(),
        'overdue': [r for r in rows if r['overdue']],
        'due_today': [r for r in rows if not r['overdue']],
        'more': max(open_tasks.count() - len(rows), 0),
        'unread': unread,
    }


def send_digest(user, today=None):
    """Manda el resumen del día si corresponde. Devuelve True si se envió."""
    from accounts.models import User

    today = today or timezone.localdate()
    if not user.is_active or not user.email_digest or user.last_digest_on == today:
        return False
    ctx = digest_for(user, today)
    if ctx is None:
        return False
    # Marca primero (de forma atómica): si dos procesos corren a la vez, solo uno lo envía.
    claimed = User.objects.filter(pk=user.pk).exclude(last_digest_on=today).update(last_digest_on=today)
    if not claimed:
        return False
    ctx['my_tasks_url'] = f'{settings.FRONTEND_URL}/mis-tareas'
    return send_template('digest', user.email, f'Tu resumen del {today:%d/%m}', ctx)

