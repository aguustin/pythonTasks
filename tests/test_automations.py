"""Automatizaciones: que hagan lo que dicen, solo dentro de su proyecto y sin dar acceso de más."""
from boards.models import Column, Label, Task
from notifications.models import Notification
from tests.helpers import BaseAPITest


class AutomationTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.ana = self.make_user('ana')
        self.outsider = self.make_user('outsider')
        self.org = self.make_org(self.owner)
        self.add_member(self.org, self.ana)
        self.add_member(self.org, self.outsider)
        self.board = self.make_board(self.owner, self.org, visibility='private')['id']
        self.as_user(self.owner)
        self.client.post(f'/api/v1/boards/{self.board}/members/', {'user_id': self.ana.id, 'role': 'editor'}, format='json')
        self.done = Column.objects.get(board_id=self.board, is_done=True)
        self.label = Label.objects.create(board_id=self.board, name='Urgente')

    def rule(self, **data):
        return self.client.post(f'/api/v1/boards/{self.board}/automations/', data, format='json')

    def test_only_leader_and_valid_params(self):
        self.as_user(self.ana)
        self.assertEqual(self.rule(trigger='task_created', action='set_priority', priority='high').status_code, 403)
        self.as_user(self.owner)
        self.assertEqual(self.rule(trigger='task_moved', action='set_priority', priority='high').status_code, 400)  # sin columna
        self.assertEqual(self.rule(trigger='task_created', action='assign', user=self.outsider.id).status_code, 400)  # sin acceso
        res = self.rule(trigger='task_created', action='notify', audience='leaders', priority='high')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['priority'], '')  # se limpia lo que la acción no usa

    def test_created_rules_apply(self):
        self.rule(trigger='task_created', action='assign', user=self.ana.id)
        self.rule(trigger='task_created', action='set_priority', priority='urgent')
        self.rule(trigger='task_created', action='add_label', label=self.label.id)
        task = self.make_task(self.board, title='Nueva')
        t = Task.objects.get(pk=task['id'])
        self.assertEqual(list(t.assignees.values_list('id', flat=True)), [self.ana.id])
        self.assertEqual(t.priority, 'urgent')
        self.assertEqual(list(t.labels.values_list('name', flat=True)), ['Urgente'])
        self.assertTrue(Notification.objects.filter(recipient=self.ana, verb='assigned').exists())

    def test_moved_to_done_notifies_and_paused_rules_do_nothing(self):
        rule = self.rule(trigger='task_moved', column=self.done.id, action='notify', audience='user', user=self.ana.id).data
        paused = self.rule(trigger='task_moved', column=self.done.id, action='set_due', days=3).data
        self.client.patch(f"/api/v1/boards/{self.board}/automations/{paused['id']}/", {'enabled': False}, format='json')
        task = self.make_task(self.board, title='T')['id']
        self.client.post(f'/api/v1/tasks/{task}/complete/')
        n = Notification.objects.get(recipient=self.ana, verb='automation')
        self.assertEqual(n.data['what'], f'pasó a «{self.done.name}»')
        self.assertIsNone(Task.objects.get(pk=task).due_date)
        self.assertEqual(rule['summary'], f'al pasar a «{self.done.name}»: aviso')

    def test_assign_skips_people_who_lost_access(self):
        self.rule(trigger='task_created', action='assign', user=self.ana.id)
        member = self.client.get(f'/api/v1/boards/{self.board}/members/').data
        ana_membership = next(m for m in member if m['user']['id'] == self.ana.id)['id']
        self.client.delete(f'/api/v1/boards/{self.board}/members/{ana_membership}/')
        task = self.make_task(self.board, title='T')['id']
        self.assertEqual(Task.objects.get(pk=task).assignees.count(), 0)


class SetDueKeepsExplicitDatesTests(BaseAPITest):
    def test_set_due_only_fills_missing_dates(self):
        owner = self.make_user('owner')
        org = self.make_org(owner)
        board = self.make_board(owner, org)['id']
        self.as_user(owner)
        self.client.post(f'/api/v1/boards/{board}/automations/', {'trigger': 'task_created', 'action': 'set_due', 'days': 3}, format='json')
        with_date = self.make_task(board, title='Con fecha', due_date='2030-01-15')
        without = self.make_task(board, title='Sin fecha')
        self.assertEqual(with_date['due_date'], '2030-01-15')
        self.assertIsNotNone(without['due_date'])
