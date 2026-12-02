"""Adjuntos: privados, solo tipos seguros, permisos correctos y sin archivos huérfanos."""
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from boards.models import Attachment
from tests.helpers import BaseAPITest
from workspaces.models import OrgRole

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64
PDF = b'%PDF-1.7\n' + b'x' * 64
MEDIA = tempfile.mkdtemp(prefix='vx-adjuntos-')


@override_settings(MEDIA_ROOT=MEDIA, MAX_UPLOAD_ATTACHMENT_MB=1)
class AttachmentTests(BaseAPITest):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.owner = self.make_user('owner')
        self.viewer = self.make_user('viewer')
        self.outsider = self.make_user('outsider')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.viewer, role=OrgRole.MEMBER)
        other = self.make_org(self.outsider)  # noqa: F841 — otra organización
        self.board = self.make_board(self.owner, self.org, visibility='organization', organization_role='viewer')['id']
        self.as_user(self.owner)
        self.task = self.make_task(self.board, title='Góndola')['id']

    def upload(self, name, content, task=None):
        return self.client.post(f'/api/v1/tasks/{task or self.task}/attachments/', {'file': SimpleUploadedFile(name, content)}, format='multipart')

    def test_upload_list_download_and_count(self):
        res = self.upload('foto góndola.png', PNG)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual((res.data['kind'], res.data['name']), ('image', 'foto góndola.png'))
        stored = Attachment.objects.get().file.name
        self.assertNotIn('góndola', stored)  # nombre al azar en el almacenamiento
        down = self.client.get(f"/api/v1/attachments/{res.data['id']}/download/?inline=1")
        self.assertEqual(down.status_code, 200)
        self.assertEqual(b''.join(down.streaming_content), PNG)
        self.assertEqual(down['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', down['Cache-Control'])  # nada en caché (equipos compartidos)
        task = next(t for t in self.client.get(f'/api/v1/boards/{self.board}/tasks/').data if t['id'] == self.task)
        self.assertEqual(task['attachments_count'], 1)

    def test_rejects_disguised_or_unsafe_files_and_size(self):
        self.assertEqual(self.upload('falsa.png', b'<html><script>alert(1)</script></html>').status_code, 400)
        self.assertEqual(self.upload('dibujo.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>').status_code, 400)
        self.assertEqual(self.upload('nota.txt', b'<!DOCTYPE html><p>x</p>').status_code, 400)
        self.assertEqual(self.upload('grande.pdf', PDF + b'x' * (1024 * 1024)).status_code, 400)
        self.assertEqual(self.upload('ok.pdf', PDF).status_code, 201)
        self.assertEqual(self.upload('lista.csv', b'producto;cantidad\nleche;4\n').status_code, 201)

    def test_permissions(self):
        self.as_user(self.viewer)
        self.assertEqual(self.upload('a.png', PNG).status_code, 403)  # lectora sin ser responsable
        self.as_user(self.owner)
        self.client.patch(f'/api/v1/tasks/{self.task}/', {'assignee_ids': [self.viewer.id]}, format='json')
        self.as_user(self.viewer)
        res = self.upload('a.png', PNG)
        self.assertEqual(res.status_code, 201)  # responsable: puede
        self.as_user(self.outsider)
        self.assertEqual(self.client.get(f"/api/v1/attachments/{res.data['id']}/download/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/attachments/{res.data['id']}/").status_code, 404)

    def test_delete_removes_file_also_with_the_task(self):
        res = self.upload('a.png', PNG)
        storage = Attachment.objects.get().file.storage
        name = Attachment.objects.get().file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete(f"/api/v1/attachments/{res.data['id']}/")
        self.assertFalse(storage.exists(name))
        self.upload('b.png', PNG)
        name = Attachment.objects.get().file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete(f'/api/v1/tasks/{self.task}/')
        self.assertFalse(storage.exists(name))
