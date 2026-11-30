"""Auditoría y retención: que registre lo sensible, que solo la vean los responsables y que la retención borre lo justo."""
from datetime import timedelta

from django.utils import timezone

from boards.models import Activity
from tests.helpers import BaseAPITest
from workspaces.models import AuditEvent, Membership, OrgRole


class AuditTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.admin = self.make_user('admin')
        self.member = self.make_user('member')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.admin, role=OrgRole.ADMIN)
        self.membership = self.add_member(self.org, self.member)

    def events(self, user=None, query=''):
        self.as_user(user or self.owner)
        return self.client.get(f'/api/v1/organizations/{self.org.id}/audit/{query}')

    def test_only_managers_see_it(self):
        self.assertEqual(self.events(self.member).status_code, 403)
        self.assertEqual(self.events(self.admin).status_code, 200)

    def test_records_role_changes_and_deleted_projects(self):
        self.as_user(self.owner)
        self.client.patch(f'/api/v1/organizations/{self.org.id}/members/{self.membership.id}/', {'role': 'guest'}, format='json')
        board = self.make_board(self.owner, self.org, title='Depósito')['id']
        self.client.delete(f'/api/v1/boards/{board}/')
        verbs = [e['verb'] for e in self.events().data['results']]
        self.assertEqual(verbs[:3], ['project_deleted', 'project_created', 'member_role_changed'])
        role = AuditEvent.objects.get(verb='member_role_changed')
        self.assertEqual((role.data['from'], role.data['to'], role.actor_id), ('member', 'guest', self.owner.id))
        self.assertEqual(self.events(query='?category=project&q=depós').data['count'], 2)

    def test_retention_is_owner_only_and_purges_old_records(self):
        board = self.make_board(self.owner, self.org)['id']
        old = timezone.now() - timedelta(days=200)
        Activity.objects.filter(board_id=board).update(created_at=old)
        AuditEvent.objects.filter(organization=self.org).update(created_at=old)
        self.as_user(self.admin)
        res = self.client.patch(f'/api/v1/organizations/{self.org.id}/', {'retention_days': 90}, format='json')
        self.assertEqual(res.status_code, 403)
        self.as_user(self.owner)
        self.assertEqual(self.client.patch(f'/api/v1/organizations/{self.org.id}/', {'retention_days': 45}, format='json').status_code, 400)
        res = self.client.patch(f'/api/v1/organizations/{self.org.id}/', {'retention_days': 180}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertFalse(Activity.objects.filter(board_id=board).exists())
        # Quedan solo los eventos nuevos (el cambio de retención).
        self.assertEqual(list(AuditEvent.objects.filter(organization=self.org).values_list('verb', flat=True)), ['org_updated'])

    def test_leaving_is_recorded_with_name_snapshot(self):
        self.as_user(self.member)
        self.client.post(f'/api/v1/organizations/{self.org.id}/leave/')
        self.assertFalse(Membership.objects.filter(user=self.member, organization=self.org).exists())
        event = AuditEvent.objects.get(verb='member_left')
        self.assertTrue(event.actor_name)
