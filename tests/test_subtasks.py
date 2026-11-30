"""Subtareas: lo riesgoso es el tablero (posiciones de las columnas) y no perder ni mezclar datos."""
from boards.models import Column, Task
from tests.helpers import BaseAPITest


class SubtaskTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.viewer = self.make_user('viewer')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.viewer)
        self.board = self.make_board(self.owner, self.org, visibility='organization', organization_role='viewer')['id']
        self.as_user(self.owner)
        self.cols = list(Column.objects.filter(board_id=self.board).order_by('position'))
        self.a = self.make_task(self.board, title='A')['id']
        self.b = self.make_task(self.board, title='B')['id']

    def sub(self, parent, title='Sub'):
        return self.client.post(f'/api/v1/tasks/{parent}/subtasks/', {'title': title}, format='json')

    def positions(self, column):
        return list(Task.objects.filter(column=column, parent__isnull=True).order_by('position').values_list('title', 'position'))

    def test_create_and_depth_limit(self):
        res = self.sub(self.a)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['parent'], self.a)
        self.assertEqual(self.sub(res.data['id']).status_code, 400)
        self.as_user(self.viewer)
        self.assertEqual(self.sub(self.a).status_code, 403)

    def test_subtasks_do_not_disturb_board_positions(self):
        s1 = self.sub(self.a, 'S1').data['id']
        self.sub(self.a, 'S2')
        # Mover una tarjeta al principio de la columna: las subtareas no ocupan lugares.
        res = self.client.post(f'/api/v1/tasks/{self.b}/move/', {'column': self.cols[0].id, 'position': 0}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.positions(self.cols[0]), [('B', 0), ('A', 1)])
        # Terminar una subtarea cambia su estado y nada más.
        done = self.client.post(f'/api/v1/tasks/{s1}/complete/')
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(Task.objects.get(pk=s1).column.is_done, True)
        self.assertEqual(Task.objects.get(pk=s1).position, 0)
        self.assertEqual(self.positions(self.cols[-1]), [])
        new = self.make_task(self.board, title='C')
        self.assertEqual(new['position'], 2)

    def test_progress_counts_only_board_cards_and_delete_cascades(self):
        self.sub(self.a)
        project = self.client.get(f'/api/v1/boards/{self.board}/').data
        self.assertEqual(project['tasks_total'], 2)
        parent = next(t for t in self.client.get(f'/api/v1/boards/{self.board}/tasks/').data if t['id'] == self.a)
        self.assertEqual((parent['subtasks_total'], parent['subtasks_done']), (1, 0))
        self.client.delete(f'/api/v1/tasks/{self.a}/')
        self.assertEqual(Task.objects.filter(board_id=self.board).count(), 1)

    def test_duplicate_keeps_hierarchy(self):
        self.sub(self.a, 'S1')
        res = self.client.post(f'/api/v1/boards/{self.board}/duplicate/', {'title': 'Copia', 'include_tasks': True}, format='json')
        copy = Task.objects.get(board_id=res.data['id'], title='S1')
        self.assertEqual(copy.parent.title, 'A')
        self.assertEqual(copy.parent.board_id, res.data['id'])

    def test_delete_column_moves_subtasks_without_touching_their_order(self):
        s1 = self.sub(self.a, 'S1').data['id']
        res = self.client.delete(f'/api/v1/boards/{self.board}/columns/{self.cols[0].id}/?move_to={self.cols[1].id}')
        self.assertIn(res.status_code, (200, 204), getattr(res, 'data', None))
        sub = Task.objects.get(pk=s1)
        self.assertEqual((sub.column_id, sub.position), (self.cols[1].id, 0))
        self.assertEqual(self.positions(self.cols[1]), [('A', 0), ('B', 1)])
