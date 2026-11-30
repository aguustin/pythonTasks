"""Calendario personal en formato iCal (RFC 5545): mis tareas abiertas con vencimiento, como eventos de día completo."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from boards.access import visible_boards
from boards.models import Priority, Task

MAX_EVENTS = 1000
PRIORITY_NAMES = dict(Priority.choices)


def _escape(text):
    return (str(text).replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,')
            .replace('\r', '').replace('\n', '\\n'))


def _fold(line):
    """Corta líneas a 75 octetos (sin partir caracteres UTF-8), como pide el estándar."""
    out, current = [], b''
    for ch in line:
        b = ch.encode('utf-8')
        limit = 75 if not out else 74  # las líneas siguientes empiezan con un espacio
        if len(current) + len(b) > limit:
            out.append(current)
            current = b''
        current += b
    out.append(current)
    return '\r\n '.join(part.decode('utf-8') for part in out)


def build_ics(user):
    tasks = (
        Task.objects.filter(
            assignees=user, board__in=visible_boards(user), board__archived_at__isnull=True,
            column__is_done=False, due_date__isnull=False,
        )
        .select_related('board', 'board__organization', 'parent')
        .order_by('due_date', 'id')[:MAX_EVENTS]
    )
    stamp = timezone.now().strftime('%Y%m%dT%H%M%SZ')
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Velatrix One//Projects//ES', 'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH', 'X-WR-CALNAME:Mis tareas · Velatrix', 'X-PUBLISHED-TTL:PT1H',
    ]
    for t in tasks:
        start = t.start_date if t.start_date and t.start_date <= t.due_date else t.due_date
        link = f'{settings.FRONTEND_URL}/proyectos/{t.board_id}?tarea={t.pk}'
        details = [f'Proyecto: {t.board.title} ({t.board.organization.name})',
                   f'Prioridad: {PRIORITY_NAMES.get(t.priority, t.priority)}']
        if t.parent_id:
            details.append(f'Subtarea de: {t.parent.title}')
        details.append(link)
        lines += [
            'BEGIN:VEVENT',
            f'UID:task-{t.pk}@velatrix-projects',
            f'DTSTAMP:{stamp}',
            f'DTSTART;VALUE=DATE:{start:%Y%m%d}',
            f'DTEND;VALUE=DATE:{t.due_date + timedelta(days=1):%Y%m%d}',
            f'SUMMARY:{_escape(t.title)}',
            f'DESCRIPTION:{_escape(chr(10).join(details))}',
            f'URL:{link}',
            'TRANSP:TRANSPARENT',
            'END:VEVENT',
        ]
    lines.append('END:VCALENDAR')
    return '\r\n'.join(_fold(line) for line in lines) + '\r\n'
