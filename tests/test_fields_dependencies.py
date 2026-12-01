"""Campos personalizados y dependencias: validar bien los valores y no permitir ciclos."""
from boards.models import Task
from tests.helpers import BaseAPITest


class CustomFieldTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.editor = self.make_user('editor')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.editor)
        self.board = self.make_board(self.owner, self.org, visibility='organization', organization_role='editor')['id']
        self.other = self.make_board(self.owner, self.org, visibility='organization')['id']
        self.as_user(self.owner)
        self.task = self.make_task(self.board, title='T')['id']
        self.zona = self.field(self.board, name='Zona', kind='select', options=[{'label': 'Norte'}, {'label': 'Sur'}]).data
        self.monto = self.field(self.board, name='Monto', kind='number').data

    def field(self, board, **data):
        return self.client.post(f'/api/v1/boards/{board}/fields/', data, format='json')

    def patch(self, custom):
        return self.client.patch(f'/api/v1/tasks/{self.task}/', {'custom': custom}, format='json')

    def test_only_leader_manages_fields(self):
        self.as_user(self.editor)
        self.assertEqual(self.field(self.board, name='X', kind='text').status_code, 403)
        self.assertEqual(self.client.get(f'/api/v1/boards/{self.board}/fields/').status_code, 200)

    def test_values_are_validated_merged_and_cleared(self):
        norte = self.zona['options'][0]['id']
        self.as_user(self.editor)
        res = self.patch({str(self.zona['id']): norte, str(self.monto['id']): '1500,5'})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['custom'], {str(self.zona['id']): norte, str(self.monto['id']): 1500.5})
        self.assertEqual(self.patch({str(self.zona['id']): 'nope'}).status_code, 400)
        self.assertEqual(self.patch({str(self.monto['id']): 'abc'}).status_code, 400)
        res = self.patch({str(self.monto['id']): None})
        self.assertEqual(res.data['custom'], {str(self.zona['id']): norte})

    def test_field_from_other_project_is_rejected(self):
        foreign = self.field(self.other, name='Ajeno', kind='text').data
        self.assertEqual(self.patch({str(foreign['id']): 'x'}).status_code, 400)

    def test_deleting_field_or_option_drops_values(self):
        sur = self.zona['options'][1]['id']
        self.patch({str(self.zona['id']): sur, str(self.monto['id']): 3})
        res = self.client.patch(f"/api/v1/boards/{self.board}/fields/{self.zona['id']}/",
                                {'options': [self.zona['options'][0]]}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.client.delete(f"/api/v1/boards/{self.board}/fields/{self.monto['id']}/")
        self.assertEqual(Task.objects.get(pk=self.task).custom, {})


class DependencyTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.org = self.make_org(self.owner)
        self.board = self.make_board(self.owner, self.org)['id']
        self.other = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)
        self.a, self.b, self.c = (self.make_task(self.board, title=t)['id'] for t in 'ABC')

    def depend(self, task, blocker):
        return self.client.post(f'/api/v1/tasks/{task}/dependencies/', {'blocked_by': blocker}, format='json')

    def test_add_remove_and_no_cycles(self):
        self.assertEqual(self.depend(self.b, self.a).status_code, 200)
        res = self.depend(self.c, self.b)
        self.assertEqual(res.data['blocked_by'], [self.b])
        self.assertEqual(self.depend(self.a, self.c).status_code, 400)  # A ← B ← C ← A
        self.assertEqual(self.depend(self.a, self.a).status_code, 400)
        res = self.client.delete(f'/api/v1/tasks/{self.c}/dependencies/{self.b}/')
        self.assertEqual(res.data['blocked_by'], [])

    def test_only_same_project_cards(self):
        foreign = self.make_task(self.other, title='X')['id']
        self.assertEqual(self.depend(self.a, foreign).status_code, 400)
        sub = self.client.post(f'/api/v1/tasks/{self.a}/subtasks/', {'title': 'S'}, format='json').data['id']
        self.assertEqual(self.depend(self.b, sub).status_code, 400)

    def test_duplicate_copies_dependencies(self):
        self.depend(self.b, self.a)
        res = self.client.post(f'/api/v1/boards/{self.board}/duplicate/', {'title': 'Copia', 'include_tasks': True}, format='json')
        copy_b = Task.objects.get(board_id=res.data['id'], title='B')
        self.assertEqual([t.title for t in copy_b.blocked_by.all()], ['A'])
        self.assertEqual(copy_b.blocked_by.get().board_id, res.data['id'])


class CreateWithLabelsAndFieldsTests(BaseAPITest):
    """Crear una tarea por la API con etiquetas y campos desde el inicio (antes daba error 500)."""

    def test_create_with_labels_and_custom(self):
        owner = self.make_user('owner')
        org = self.make_org(owner)
        board = self.make_board(owner, org)['id']
        self.as_user(owner)
        label = self.client.post(f'/api/v1/boards/{board}/labels/', {'name': 'Lácteos'}, format='json').data
        field = self.client.post(f'/api/v1/boards/{board}/fields/', {'name': 'Monto', 'kind': 'number'}, format='json').data
        task = self.make_task(board, title='T', label_ids=[label['id']], custom={str(field['id']): '12,5'})
        self.assertEqual([lb['id'] for lb in task['labels']], [label['id']])
        self.assertEqual(task['custom'], {str(field['id']): 12.5})
