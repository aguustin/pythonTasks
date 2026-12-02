"""Categorías del proyecto y filtros de la actividad de la organización."""
from boards.models import Task
from tests.helpers import BaseAPITest
from workspaces.models import OrgRole


class CategoryTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.editor = self.make_user('editor')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.editor, role=OrgRole.MEMBER)
        self.board = self.make_board(self.owner, self.org, visibility='organization', organization_role='editor')['id']
        self.other = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)
        self.cat = self.client.post(f'/api/v1/boards/{self.board}/categories/', {'name': 'Lácteos', 'color': 'blue'}, format='json').data
        self.task = self.make_task(self.board, title='T')['id']

    def test_only_leader_manages_and_editor_assigns(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.post(f'/api/v1/boards/{self.board}/categories/', {'name': 'X'}, format='json').status_code, 403)
        res = self.client.patch(f'/api/v1/tasks/{self.task}/', {'category': self.cat['id']}, format='json')
        self.assertEqual(res.data['category'], self.cat['id'])

    def test_category_from_other_project_is_rejected_and_delete_leaves_tasks(self):
        foreign = self.client.post(f'/api/v1/boards/{self.other}/categories/', {'name': 'Ajena'}, format='json').data
        self.assertEqual(self.client.patch(f'/api/v1/tasks/{self.task}/', {'category': foreign['id']}, format='json').status_code, 400)
        self.client.patch(f'/api/v1/tasks/{self.task}/', {'category': self.cat['id']}, format='json')
        self.client.delete(f"/api/v1/boards/{self.board}/categories/{self.cat['id']}/")
        self.assertIsNone(Task.objects.get(pk=self.task).category_id)

    def test_duplicate_copies_categories(self):
        self.client.patch(f'/api/v1/tasks/{self.task}/', {'category': self.cat['id']}, format='json')
        res = self.client.post(f'/api/v1/boards/{self.board}/duplicate/', {'title': 'Copia', 'include_tasks': True}, format='json')
        copy = Task.objects.get(board_id=res.data['id'], title='T')
        self.assertEqual((copy.category.name, copy.category.board_id), ('Lácteos', res.data['id']))

    def test_org_activity_filters(self):
        res = self.client.get(f'/api/v1/organizations/{self.org.id}/activity/?board={self.other}')
        self.assertTrue(all(a['board'] == self.other for a in res.data['results']))
        self.as_user(self.editor)
        res = self.client.get(f'/api/v1/organizations/{self.org.id}/activity/?board={self.other}')  # privado: no lo ve
        self.assertEqual(res.data['count'], 0)
        res = self.client.get(f'/api/v1/organizations/{self.org.id}/activity/?actor={self.owner.id}')
        self.assertTrue(res.data['count'] > 0)
