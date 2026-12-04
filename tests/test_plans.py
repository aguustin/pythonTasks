"""Planes: cada límite frena lo nuevo con 403 plan_limit, nunca borra lo que ya hay."""
import tempfile
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from boards.models import Activity, Attachment
from tests.helpers import BaseAPITest
from workspaces import plans
from workspaces.models import Invitation, OrgRole

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix='vx-planes-'))
class PlanLimitTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.org = self.make_org(self.owner)
        self.org.plan = plans.FREE
        self.org.save(update_fields=['plan'])

    def set_plan(self, code):
        self.org.plan = code
        self.org.save(update_fields=['plan'])

    def assertPlanLimit(self, res):
        self.assertEqual(res.status_code, 403, res.data)
        self.assertEqual(res.data['detail'].code, 'plan_limit')

    def invite(self, role='member', email=''):
        self.as_user(self.owner)
        return self.client.post(f'/api/v1/organizations/{self.org.id}/invitations/', {'role': role, 'email': email}, format='json')

    def test_members_count_pending_invitations(self):
        self.add_member(self.org, self.make_user('ana'))
        self.assertEqual(self.invite().status_code, 201)       # 2 integrantes + 1 pendiente = 3
        self.assertPlanLimit(self.invite())
        self.set_plan(plans.SHOP)
        self.assertEqual(self.invite().status_code, 201)

    def test_join_rechecks_limit(self):
        inv = self.invite().data
        self.add_member(self.org, self.make_user('ana'))
        self.add_member(self.org, self.make_user('beto'))   # ya son 3
        self.as_user(self.make_user('carla'))
        self.assertPlanLimit(self.client.post(f"/api/v1/invitations/{inv['token']}/"))

    def test_guests_need_team_plan(self):
        self.assertPlanLimit(self.invite(role='guest'))
        m = self.add_member(self.org, self.make_user('ana'))
        self.as_user(self.owner)
        self.assertPlanLimit(self.client.patch(f'/api/v1/organizations/{self.org.id}/members/{m.id}/', {'role': 'guest'}, format='json'))
        self.set_plan(plans.TEAM)
        self.assertEqual(self.invite(role='guest').status_code, 201)

    def test_active_projects_and_restore(self):
        boards = [self.make_board(self.owner, self.org)['id'] for _ in range(3)]
        self.as_user(self.owner)
        self.assertPlanLimit(self.client.post('/api/v1/boards/', {'organization': self.org.id, 'title': 'X'}, format='json'))
        self.assertPlanLimit(self.client.post(f'/api/v1/boards/{boards[0]}/duplicate/', {'title': 'Copia'}, format='json'))
        self.client.post(f'/api/v1/boards/{boards[0]}/archive/')
        self.make_board(self.owner, self.org)                 # archivar libera un lugar
        self.as_user(self.owner)
        self.assertPlanLimit(self.client.post(f'/api/v1/boards/{boards[0]}/restore/'))

    def test_storage_and_file_size(self):
        board = self.make_board(self.owner, self.org)['id']
        task = self.make_task(board)['id']
        url = f'/api/v1/tasks/{task}/attachments/'
        with mock.patch.object(plans, 'storage_used', return_value=200 * plans.MB - 10):
            self.assertPlanLimit(self.client.post(url, {'file': SimpleUploadedFile('a.png', PNG)}, format='multipart'))
        self.assertEqual(self.client.post(url, {'file': SimpleUploadedFile('a.png', PNG)}, format='multipart').status_code, 201)
        self.assertEqual(Attachment.objects.count(), 1)

    def test_automations_per_plan(self):
        board = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)
        rule = lambda: self.client.post(f'/api/v1/boards/{board}/automations/',  # noqa: E731
                                        {'trigger': 'task_created', 'action': 'set_priority', 'priority': 'high'}, format='json')
        self.assertPlanLimit(rule())
        self.set_plan(plans.SHOP)
        for _ in range(6):
            self.assertEqual(rule().status_code, 201)
        self.assertPlanLimit(rule())

    def test_feature_gates(self):
        board = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)
        org = f'/api/v1/organizations/{self.org.id}'
        self.assertPlanLimit(self.client.post(f'/api/v1/boards/{board}/fields/', {'name': 'Zona', 'kind': 'text'}, format='json'))
        self.assertPlanLimit(self.client.post(f'{org}/teams/', {'name': 'Caja'}, format='json'))
        self.assertPlanLimit(self.client.post(f'{org}/webhooks/', {'url': 'https://example.com/h', 'events': ['task_created']}, format='json'))
        self.assertPlanLimit(self.client.get(f'{org}/audit/'))
        self.assertPlanLimit(self.client.get(f'{org}/workload/'))
        self.assertPlanLimit(self.client.patch(f'{org}/', {'retention_days': 90}, format='json'))
        self.assertPlanLimit(self.client.post(f'/api/v1/boards/{board}/import/', {'file': SimpleUploadedFile('t.csv', b'titulo\nA\n')}, format='multipart'))
        self.set_plan(plans.SHOP)
        self.assertEqual(self.client.post(f'/api/v1/boards/{board}/fields/', {'name': 'Zona', 'kind': 'text'}, format='json').status_code, 201)

    def test_history_is_hidden_not_deleted(self):
        board = self.make_board(self.owner, self.org)['id']
        old = Activity.objects.filter(board_id=board).first()
        Activity.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))
        self.as_user(self.owner)
        ids = lambda: [a['id'] for a in self.client.get(f'/api/v1/boards/{board}/activity/').data['results']]  # noqa: E731
        self.assertNotIn(old.pk, ids())
        self.set_plan(plans.SHOP)
        self.assertIn(old.pk, ids())

    def test_summary_for_managers_only(self):
        self.as_user(self.owner)
        res = self.client.get(f'/api/v1/organizations/{self.org.id}/plan/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data['plan']['code'], res.data['usage']['members']['used']), ('free', 1))
        member = self.make_user('ana')
        self.add_member(self.org, member)
        self.as_user(member)
        self.assertEqual(self.client.get(f'/api/v1/organizations/{self.org.id}/plan/').status_code, 403)

    def test_over_limit_keeps_existing_data(self):
        for name in ('ana', 'beto', 'carla', 'dani'):
            self.add_member(self.org, self.make_user(name))  # 5 > 3 (p. ej. después de bajar de plan)
        Invitation.objects.all().delete()
        self.assertPlanLimit(self.invite())
        self.as_user(self.owner)
        self.assertEqual(len(self.client.get(f'/api/v1/organizations/{self.org.id}/members/').data), 5)
        self.assertEqual(self.org.memberships.filter(role=OrgRole.MEMBER).count(), 4)
