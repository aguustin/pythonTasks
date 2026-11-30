"""Integraciones: el calendario no muestra de más y los webhooks no salen a la red interna y van firmados."""
import hashlib
import hmac
import json
import socket
from unittest import mock

from integrations.models import Webhook
from integrations.webhooks import UnsafeURL, check_url
from tests.helpers import BaseAPITest
from workspaces.models import OrgRole

PUBLIC = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]
PRIVATE = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('10.0.0.5', 443))]


class CalendarFeedTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.ana = self.make_user('ana')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.ana)
        self.open = self.make_board(self.owner, self.org, visibility='organization', title='Abierto')['id']
        self.private = self.make_board(self.owner, self.org, visibility='private', title='Privado')['id']
        self.as_user(self.owner)
        self.make_task(self.open, title='Reponer; góndola, norte', due_date='2026-12-10', assignee_ids=[self.ana.id])
        self.make_task(self.open, title='Sin fecha', assignee_ids=[self.ana.id])
        secret = self.make_task(self.private, title='Secreta', due_date='2026-12-11')['id']
        from boards.models import Task
        Task.objects.get(pk=secret).assignees.add(self.ana)  # quedó asignada pero ya no tiene acceso

    def feed(self, url):
        self.client.credentials()
        return self.client.get('/api/v1/calendar/' + url.rsplit('/ical/', 1)[1])

    def test_feed_has_only_visible_dated_tasks_and_token_rotates(self):
        self.as_user(self.ana)
        url = self.client.get('/api/v1/me/calendar/').data['url']
        res = self.feed(url)
        self.assertEqual(res.status_code, 200)
        body = res.content.decode()
        self.assertIn('SUMMARY:Reponer\\; góndola\\, norte', body)
        self.assertIn('DTSTART;VALUE=DATE:20261210', body)
        self.assertNotIn('Secreta', body)
        self.assertNotIn('Sin fecha', body)
        self.as_user(self.ana)
        new_url = self.client.post('/api/v1/me/calendar/').data['url']
        self.assertNotEqual(new_url, url)
        self.assertEqual(self.feed(url).status_code, 404)
        self.assertEqual(self.feed(new_url).status_code, 200)


@mock.patch('integrations.webhooks.socket.getaddrinfo', return_value=PUBLIC)
class WebhookTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.member = self.make_user('member')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.member, role=OrgRole.MEMBER)
        self.board = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)

    def create(self, **data):
        return self.client.post(f'/api/v1/organizations/{self.org.id}/webhooks/',
                                {'url': 'https://hooks.example.com/x', 'events': ['task_created'], **data}, format='json')

    def test_url_safety(self, _dns):
        for bad in ['http://hooks.example.com', 'https://localhost/x', 'https://127.0.0.1/x', 'https://10.1.2.3/',
                    'https://user:pw@hooks.example.com/', 'ftp://hooks.example.com']:
            with self.assertRaises(UnsafeURL, msg=bad):
                check_url(bad)
        with mock.patch('integrations.webhooks.socket.getaddrinfo', return_value=PRIVATE):
            with self.assertRaises(UnsafeURL):
                check_url('https://interno.example.com/')
        self.assertEqual(self.create(url='https://192.168.0.10/hook').status_code, 400)

    def test_only_managers(self, _dns):
        self.as_user(self.member)
        self.assertEqual(self.create().status_code, 403)

    def test_delivers_signed_payload_on_task_created(self, _dns):
        res = self.create()
        self.assertEqual(res.status_code, 201, res.data)
        secret = res.data['secret']
        self.assertNotIn('secret', self.client.get(f'/api/v1/organizations/{self.org.id}/webhooks/').data[0])
        sent = []

        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        with mock.patch('integrations.webhooks._opener.open', side_effect=lambda req, timeout: sent.append(req) or Resp()):
            self.make_task(self.board, title='Nueva')
        self.assertEqual(len(sent), 1)
        req = sent[0]
        payload = json.loads(req.data)
        self.assertEqual((payload['event'], payload['task']['title']), ('task_created', 'Nueva'))
        expected = 'sha256=' + hmac.new(secret.encode(), req.data, hashlib.sha256).hexdigest()
        self.assertEqual(req.get_header('X-velatrix-signature'), expected)
        self.assertNotIn('@', json.dumps(payload))  # sin emails

    def test_pauses_after_repeated_failures(self, _dns):
        self.create()
        with mock.patch('integrations.webhooks._opener.open', side_effect=OSError('caído')):
            for i in range(Webhook.MAX_FAILURES):
                self.make_task(self.board, title=f'T{i}')
        hook = Webhook.objects.get()
        self.assertFalse(hook.enabled)
        self.assertEqual(hook.failures, Webhook.MAX_FAILURES)
