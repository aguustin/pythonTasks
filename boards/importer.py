"""
Importar tareas desde Excel (.xlsx) o CSV a un proyecto.

POST /boards/<board_pk>/import/  (multipart: file, mapping=<json>, commit=1)
- Sin `commit`: vista previa → columnas del archivo, correspondencia sugerida, primeras filas ya
  interpretadas y avisos. No guarda nada.
- Con `commit=1`: crea las tareas en una sola transacción (todo o nada) y devuelve el resumen.

Reglas: editor o más. Hasta 1000 filas y 5 MB. Responsables: por email o nombre, solo personas con
acceso al proyecto. Columna, etiquetas y categoría: por nombre (las que no existen se ignoran con
aviso; no se crean). No se disparan automatizaciones ni avisos: una importación no es "trabajo nuevo".
"""
import csv
import io
import json
import re
import unicodedata
from datetime import date, datetime

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from workspaces import plans
from boards import services
from boards.access import BoardRole, board_role
from boards.models import Activity, Category, Label, Priority, Task
from boards.views import BoardScopedMixin

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 1000
PREVIEW_ROWS = 8
MAX_LISTED = 50

FIELDS = ('title', 'description', 'column', 'assignees', 'start_date', 'due_date', 'priority', 'labels', 'category')
SYNONYMS = {
    'title': ('titulo', 'tarea', 'nombre', 'asunto', 'title', 'task', 'name'),
    'description': ('descripcion', 'detalle', 'detalles', 'notas', 'nota', 'description', 'notes'),
    'column': ('columna', 'estado', 'etapa', 'status', 'column', 'stage'),
    'assignees': ('responsable', 'responsables', 'asignado', 'asignada', 'asignados', 'encargado', 'encargada',
                  'assignee', 'assignees', 'owner'),
    'start_date': ('inicio', 'fecha de inicio', 'fecha inicio', 'desde', 'start', 'start date'),
    'due_date': ('vencimiento', 'fecha limite', 'vence', 'entrega', 'fecha de entrega', 'fecha', 'hasta',
                 'due', 'due date', 'deadline'),
    'priority': ('prioridad', 'priority'),
    'labels': ('etiquetas', 'etiqueta', 'labels', 'label', 'tags'),
    'category': ('categoria', 'rubro', 'tipo', 'category'),
}
PRIORITIES = {
    'baja': Priority.LOW, 'low': Priority.LOW,
    'media': Priority.MEDIUM, 'normal': Priority.MEDIUM, 'medium': Priority.MEDIUM,
    'alta': Priority.HIGH, 'high': Priority.HIGH,
    'urgente': Priority.URGENT, 'urgent': Priority.URGENT,
}
DATE_FORMATS = ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d', '%d/%m/%y', '%d-%m-%y', '%Y/%m/%d')


def norm(text):
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', text).strip().lower()


def cell_text(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ── Lectura del archivo ──────────────────────────────────────────────────────

def _read_xlsx(raw):
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception:
        raise ValidationError({'file': 'No se pudo leer el Excel. Guardalo de nuevo como .xlsx e intentá otra vez.'})
    try:
        ws = wb.worksheets[0]
        rows = []
        for row in ws.iter_rows(values_only=True):
            if len(rows) > MAX_ROWS + 1:
                break
            rows.append(list(row[:40]))
        return rows
    finally:
        wb.close()


def _read_csv(raw):
    for encoding in ('utf-8-sig', 'cp1252'):  # Excel en castellano guarda CSV en Windows-1252
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=';,\t')
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ';' if sample.count(';') > sample.count(',') else ','
    rows = []
    for row in csv.reader(io.StringIO(text), dialect):
        if len(rows) > MAX_ROWS + 1:
            break
        rows.append(row[:40])
    return rows


def read_rows(upload):
    if upload.size > MAX_BYTES:
        raise ValidationError({'file': 'El archivo no puede pesar más de 5 MB.'})
    raw = upload.read()
    name = (upload.name or '').lower()
    if raw[:4] == b'PK\x03\x04' or name.endswith('.xlsx'):
        rows = _read_xlsx(raw)
    elif name.endswith(('.csv', '.txt', '.tsv')):
        rows = _read_csv(raw)
    else:
        raise ValidationError({'file': 'Usá un archivo de Excel (.xlsx) o CSV.'})
    rows = [[cell_text(c) if not isinstance(c, (date, datetime)) else c for c in r] for r in rows]
    rows = [r for r in rows if any(cell_text(c) for c in r)]  # sin filas vacías
    if len(rows) < 2:
        raise ValidationError({'file': 'El archivo no tiene filas: la primera fila son los títulos de las columnas y después una tarea por fila.'})
    if len(rows) - 1 > MAX_ROWS:
        raise ValidationError({'file': f'Se pueden importar hasta {MAX_ROWS} tareas por vez. Dividí el archivo.'})
    headers = [cell_text(h) or f'Columna {i + 1}' for i, h in enumerate(rows[0])]
    width = len(headers)
    return headers, [(r + [''] * width)[:width] for r in rows[1:]]


def suggest(headers):
    """Correspondencia sugerida {campo: índice de columna del archivo}."""
    mapping, used = {}, set()
    normalized = [norm(h) for h in headers]
    for field in FIELDS:
        for i, h in enumerate(normalized):
            if i not in used and h in SYNONYMS[field]:
                mapping[field] = i
                used.add(i)
                break
    if 'title' not in mapping and headers:
        free = [i for i in range(len(headers)) if i not in used]
        if free:
            mapping['title'] = free[0]
    return mapping


# ── Interpretación de cada fila ──────────────────────────────────────────────

def parse_date(value):
    if value in (None, ''):
        return None, None
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            continue
    return None, f'fecha «{text[:20]}» no reconocida (usá día/mes/año)'


class Context:
    """Lo que se necesita del proyecto para interpretar las filas (una sola consulta por cosa)."""

    def __init__(self, board):
        from accounts.models import User
        from workspaces.models import Membership

        self.board = board
        self.columns = list(board.columns.order_by('position'))
        self.col_by_name = {norm(c.name): c for c in self.columns}
        self.labels = {norm(lb.name): lb for lb in Label.objects.filter(board=board)}
        self.categories = {norm(c.name): c for c in Category.objects.filter(board=board)}
        ids = set(Membership.objects.filter(organization_id=board.organization_id).values_list('user_id', flat=True))
        ids |= set(board.members.values_list('user_id', flat=True))  # invitados agregados al proyecto
        people = [u for u in User.objects.filter(pk__in=ids, is_active=True) if board_role(u, board) is not None]
        self.by_email = {u.email.lower(): u for u in people}
        self.by_name = {}
        for u in people:
            full = norm(u.full_name)
            if full:
                self.by_name.setdefault(full, u)
                self.by_name.setdefault(full.split(' ')[0], u)  # nombre de pila, si no se repite


def interpret(row, mapping, ctx):
    """Devuelve (datos de la tarea o None si se saltea, avisos de esa fila)."""
    get = lambda f: row[mapping[f]] if f in mapping and mapping[f] < len(row) else ''  # noqa: E731
    notes = []
    title = cell_text(get('title'))
    if not title:
        return None, ['sin título: se saltea']
    data = {'title': title[:200], 'description': cell_text(get('description'))[:10000]}
    if len(title) > 200:
        notes.append('título recortado a 200 caracteres')

    column = ctx.columns[0]
    if 'column' in mapping and cell_text(get('column')):
        found = ctx.col_by_name.get(norm(get('column')))
        if found:
            column = found
        else:
            notes.append(f'columna «{cell_text(get("column"))[:30]}» no existe: va a «{column.name}»')
    data['column'] = column

    people = []
    for part in re.split(r'[,;/]| y ', cell_text(get('assignees'))):
        part = part.strip()
        if not part:
            continue
        user = ctx.by_email.get(part.lower()) or ctx.by_name.get(norm(part))
        if user and user not in people:
            people.append(user)
        elif not user:
            notes.append(f'«{part[:40]}» no tiene acceso al proyecto: queda sin asignar')
    data['assignees'] = people

    for field in ('start_date', 'due_date'):
        value, problem = parse_date(get(field))
        data[field] = value
        if problem:
            notes.append(problem)
    if data['start_date'] and data['due_date'] and data['start_date'] > data['due_date']:
        notes.append('el inicio es posterior al vencimiento: se ignora el inicio')
        data['start_date'] = None

    raw_priority = norm(get('priority'))
    data['priority'] = PRIORITIES.get(raw_priority, Priority.MEDIUM)
    if raw_priority and raw_priority not in PRIORITIES:
        notes.append(f'prioridad «{cell_text(get("priority"))[:20]}» no reconocida: queda Media')

    labels = []
    for part in re.split(r'[,;]', cell_text(get('labels'))):
        if part.strip():
            label = ctx.labels.get(norm(part))
            if label:
                labels.append(label)
            else:
                notes.append(f'etiqueta «{part.strip()[:30]}» no existe en el proyecto')
    data['labels'] = labels

    data['category'] = None
    if cell_text(get('category')):
        data['category'] = ctx.categories.get(norm(get('category')))
        if data['category'] is None:
            notes.append(f'categoría «{cell_text(get("category"))[:30]}» no existe en el proyecto')
    return data, notes


def _summary(data):
    """Fila interpretada, para mostrar en la vista previa."""
    return {
        'title': data['title'],
        'column': data['column'].name,
        'assignees': [u.full_name or u.email for u in data['assignees']],
        'start_date': data['start_date'].isoformat() if data['start_date'] else None,
        'due_date': data['due_date'].isoformat() if data['due_date'] else None,
        'priority': data['priority'],
        'labels': [lb.name for lb in data['labels']],
        'category': data['category'].name if data['category'] else None,
    }


def _mapping(request, headers):
    raw = request.data.get('mapping')
    if not raw:
        return suggest(headers)
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        raise ValidationError({'mapping': 'Correspondencia inválida.'})
    if not isinstance(value, dict):
        raise ValidationError({'mapping': 'Correspondencia inválida.'})
    mapping = {}
    for field, index in value.items():
        if field in FIELDS and isinstance(index, int) and 0 <= index < len(headers):
            mapping[field] = index
    if 'title' not in mapping:
        raise ValidationError({'mapping': 'Elegí qué columna del archivo tiene el título de las tareas.'})
    return mapping


class BoardImportView(BoardScopedMixin, APIView):
    parser_classes = [MultiPartParser]

    def post(self, request, board_pk):
        self.require(BoardRole.EDITOR)
        plans.require_feature(self.board.organization, plans.IMPORT)
        upload = request.data.get('file')
        if upload is None or not hasattr(upload, 'read'):
            raise ValidationError({'file': 'Elegí un archivo.'})
        headers, rows = read_rows(upload)
        mapping = _mapping(request, headers)
        ctx = Context(self.board)
        parsed = [(n + 2, *interpret(r, mapping, ctx)) for n, r in enumerate(rows)]  # n+2: fila del archivo
        ok = [(line, data, notes) for line, data, notes in parsed if data is not None]
        skipped = [{'row': line, 'reason': notes[0]} for line, data, notes in parsed if data is None]
        warnings = [{'row': line, 'message': m} for line, data, notes in parsed if data is not None for m in notes]

        if request.data.get('commit') != '1':
            return Response({
                'headers': headers,
                'mapping': mapping,
                'fields': FIELDS,
                'total': len(rows),
                'valid': len(ok),
                'preview': [{'row': line, **_summary(data)} for line, data, _n in ok[:PREVIEW_ROWS]],
                'skipped': skipped[:MAX_LISTED],
                'skipped_count': len(skipped),
                'warnings': warnings[:MAX_LISTED],
                'warnings_count': len(warnings),
            })
        if not ok:
            raise ValidationError({'file': 'No hay ninguna fila con título para importar.'})
        created = self._create(ok)
        return Response({'created': created, 'skipped_count': len(skipped), 'warnings_count': len(warnings)}, status=201)

    @transaction.atomic
    def _create(self, rows):
        positions = {}
        now = timezone.now()
        for _line, data, _notes in rows:
            column = data.pop('column')
            people, labels = data.pop('assignees'), data.pop('labels')
            if column.pk not in positions:
                positions[column.pk] = services.next_position(column)
            task = Task.objects.create(
                board=self.board, column=column, position=positions[column.pk], created_by=self.request.user,
                completed_at=now if column.is_done else None, **data,
            )
            positions[column.pk] += 1
            if people:
                task.assignees.set(people)
            if labels:
                task.labels.set(labels)
        services.log(self.board, self.request.user, Activity.Verb.TASKS_IMPORTED, count=len(rows))
        return len(rows)
