"""Validación y limpieza de los valores de campos personalizados (Task.custom)."""
import math
from datetime import date

MAX_TEXT = 500


def clean_custom_value(field, raw):
    """Normaliza un valor según el tipo del campo. None (o vacío) = sin valor. ValueError si no sirve."""
    kind = field.kind
    if raw is None or (isinstance(raw, str) and not raw.strip() and kind != 'checkbox'):
        return None
    if kind == 'text':
        if not isinstance(raw, str):
            raise ValueError('tiene que ser texto.')
        return ' '.join(raw.split())[:MAX_TEXT] or None
    if kind == 'number':
        if isinstance(raw, bool):
            raise ValueError('tiene que ser un número.')
        try:
            number = float(str(raw).replace(',', '.')) if isinstance(raw, str) else float(raw)
        except (TypeError, ValueError):
            raise ValueError('tiene que ser un número.') from None
        if not math.isfinite(number) or abs(number) > 1e12:
            raise ValueError('número fuera de rango.')
        return int(number) if number.is_integer() else round(number, 4)
    if kind == 'date':
        try:
            return date.fromisoformat(str(raw)).isoformat()
        except ValueError:
            raise ValueError('fecha inválida (AAAA-MM-DD).') from None
    if kind == 'select':
        if str(raw) not in {o['id'] for o in field.options}:
            raise ValueError('opción inválida.')
        return str(raw)
    if kind == 'checkbox':
        if not isinstance(raw, bool):
            raise ValueError('tiene que ser verdadero o falso.')
        return raw or None  # sin tildar = sin valor
    raise ValueError('tipo de campo desconocido.')


def visible_custom(values, fields):
    """Solo valores de campos que existen (y, en listas, de opciones que siguen existiendo)."""
    out = {}
    for key, value in (values or {}).items():
        field = fields.get(key)
        if field is None:
            continue
        if field.kind == 'select' and value not in {o['id'] for o in field.options}:
            continue
        out[key] = value
    return out


def drop_custom_values(board, field_id, keep=None):
    """Borra los valores de un campo (o, con `keep`, los que no estén en esas opciones)."""
    from boards.models import Task

    key = str(field_id)
    for task in Task.objects.filter(board=board, custom__has_key=key).only('id', 'custom'):
        if keep is not None and task.custom.get(key) in keep:
            continue
        task.custom.pop(key, None)
        task.save(update_fields=['custom'])
