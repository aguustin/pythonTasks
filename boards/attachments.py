"""
Adjuntos de tareas (fotos, PDF, documentos). Son privados:

- Se guardan con un nombre al azar (Cloudinary "raw" si está configurado; si no, disco local).
- Nunca se expone la URL del almacenamiento: se descargan por /attachments/<id>/download/,
  que verifica el acceso al proyecto en cada pedido.
- El tipo se decide por el contenido real del archivo (no por la extensión ni por lo que diga el
  navegador): una página web renombrada a .png se rechaza. Sin SVG ni HTML (podrían ejecutar código).
- Suben editores y líderes, o quien sea responsable de la tarea aunque sea lector.
"""
import os
import uuid

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.http import FileResponse
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from workspaces import plans
from boards import services
from boards.access import RoleCache, has_role, require_writable, visible_boards
from boards.models import Activity, Attachment, BoardRole, Task

MAX_PER_TASK = 20
OFFICE = {'docx', 'xlsx', 'pptx'}
LEGACY_OFFICE = {'doc', 'xls', 'ppt'}
TEXT = {'txt', 'csv'}
INLINE_KINDS = {'image', 'pdf'}  # se pueden ver en el navegador; el resto siempre se descarga
CONTENT_TYPES = {
    'jpeg': 'image/jpeg', 'png': 'image/png', 'gif': 'image/gif', 'webp': 'image/webp', 'heic': 'image/heic',
    'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'doc': 'application/msword', 'xls': 'application/vnd.ms-excel', 'ppt': 'application/vnd.ms-powerpoint',
    'txt': 'text/plain; charset=utf-8', 'csv': 'text/csv; charset=utf-8',
}


def sniff(head, ext):
    """(tipo, clave) según los primeros bytes; None si no es un tipo permitido."""
    if head.startswith(b'\xff\xd8\xff'):
        return 'image', 'jpeg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image', 'png'
    if head[:6] in (b'GIF87a', b'GIF89a'):
        return 'image', 'gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image', 'webp'
    if head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'mif1', b'heif'):
        return 'image', 'heic'
    if head.startswith(b'%PDF-'):
        return 'pdf', 'pdf'
    if head.startswith(b'PK\x03\x04') and ext in OFFICE:
        return 'document', ext
    if head.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1') and ext in LEGACY_OFFICE:
        return 'document', ext
    if ext in TEXT and b'\x00' not in head:
        lowered = head.lstrip().lower()
        if lowered.startswith((b'<!doctype', b'<html', b'<svg', b'<?xml', b'<script')):
            return None
        return 'text', ext
    return None


def _clean_name(name):
    base = os.path.basename(str(name or 'archivo')).replace('\x00', '').strip() or 'archivo'
    return base[:150]


def _can_upload(user, task, role):
    return has_role(role, BoardRole.EDITOR) or (role is not None and task.assignees.filter(pk=user.pk).exists())


def _task_for(user, task_pk):
    task = Task.objects.select_related('board').filter(pk=task_pk, board__in=visible_boards(user)).first()
    if task is None:
        raise NotFound('Tarea no encontrada.')
    return task, RoleCache(user).role(task.board)


def serialize(a):
    return {
        'id': a.pk, 'task': a.task_id, 'name': a.name, 'size': a.size, 'kind': a.kind, 'content_type': a.content_type,
        'uploaded_by': None if a.uploaded_by is None else {'id': a.uploaded_by.pk, 'full_name': a.uploaded_by.full_name},
        'created_at': a.created_at.isoformat(),
    }


class TaskAttachmentsView(generics.GenericAPIView):
    """GET/POST /tasks/<id>/attachments/ — listar (lector) y subir (editor, o responsable de la tarea)."""

    parser_classes = [MultiPartParser]
    pagination_class = None

    def get(self, request, task_pk):
        task, _ = _task_for(request.user, task_pk)
        items = task.attachments.select_related('uploaded_by').order_by('-created_at', '-id')
        return Response([serialize(a) for a in items])

    def post(self, request, task_pk):
        task, role = _task_for(request.user, task_pk)
        if not _can_upload(request.user, task, role):
            raise PermissionDenied('Solo editores o responsables de la tarea pueden adjuntar archivos.')
        require_writable(task.board)
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError({'file': 'Elegí un archivo.'})
        limit = settings.MAX_UPLOAD_ATTACHMENT_MB * 1024 * 1024
        if upload.size > limit:
            raise ValidationError({'file': f'El archivo no puede pesar más de {settings.MAX_UPLOAD_ATTACHMENT_MB} MB.'})
        if upload.size == 0:
            raise ValidationError({'file': 'El archivo está vacío.'})
        if task.attachments.count() >= MAX_PER_TASK:
            raise ValidationError({'file': f'Una tarea puede tener hasta {MAX_PER_TASK} adjuntos.'})
        plans.check_upload(task.board.organization, upload.size)
        name = _clean_name(upload.name)
        ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        head = upload.read(64)
        upload.seek(0)
        found = sniff(head, ext)
        if found is None:
            raise ValidationError({'file': 'Tipo de archivo no permitido. Podés adjuntar fotos, PDF, documentos de Office, texto o CSV.'})
        kind, key = found
        upload.name = f'{uuid.uuid4().hex}.{ "jpg" if key == "jpeg" else key }'  # nombre al azar en el almacenamiento
        attachment = Attachment.objects.create(
            task=task, uploaded_by=request.user, file=upload, name=name, size=upload.size,
            kind=kind, content_type=CONTENT_TYPES[key],
        )
        services.log(task.board, request.user, Activity.Verb.ATTACHMENT_ADDED, task=task, title=task.title, name=name)
        return Response(serialize(attachment), status=status.HTTP_201_CREATED)


class AttachmentView(APIView):
    """GET /attachments/<id>/download/?inline=1 — descarga (lector). DELETE /attachments/<id>/."""

    def _get(self, request, pk):
        attachment = Attachment.objects.select_related('task__board').filter(pk=pk, task__board__in=visible_boards(request.user)).first()
        if attachment is None:
            raise NotFound('Adjunto no encontrado.')
        return attachment

    def get(self, request, pk):
        attachment = self._get(request, pk)
        inline = request.query_params.get('inline') == '1' and attachment.kind in INLINE_KINDS
        try:
            handle = attachment.file.open('rb')
        except (FileNotFoundError, OSError):
            raise NotFound('El archivo ya no está disponible.') from None
        response = FileResponse(handle, as_attachment=not inline, filename=attachment.name, content_type=attachment.content_type)
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'  # en un equipo compartido no debe quedar en caché
        response['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
        return response

    def delete(self, request, pk):
        attachment = self._get(request, pk)
        role = RoleCache(request.user).role(attachment.task.board)
        own = attachment.uploaded_by_id == request.user.pk and _can_upload(request.user, attachment.task, role)
        if not (own or has_role(role, BoardRole.EDITOR)):
            raise PermissionDenied('Solo quien lo subió o un editor del proyecto puede borrarlo.')
        require_writable(attachment.task.board)
        task, name = attachment.task, attachment.name
        attachment.delete()
        services.log(task.board, request.user, Activity.Verb.ATTACHMENT_REMOVED, task=task, title=task.title, name=name)
        return Response(status=status.HTTP_204_NO_CONTENT)


@receiver(post_delete, sender=Attachment)
def _delete_file(sender, instance, **kwargs):
    """Al borrar el adjunto (o su tarea o proyecto), se borra también el archivo guardado."""
    if instance.file:
        storage, name = instance.file.storage, instance.file.name
        transaction.on_commit(lambda: storage.delete(name))
