"""Cobro con Mercado Pago (API simulada): checkout, activación del plan, cambio de plan, cancelación y webhook firmado."""
import hashlib
import hmac
from decimal import Decimal
from unittest import mock

from django.test import override_settings

from billing import mercadopago as mp
from billing import services
from billing.models import Payment, Subscription, WebhookEvent
from tests.helpers import BaseAPITest
from workspaces import plans
from workspaces.models import AuditEvent, OrgRole

MP = dict(MP_ACCESS_TOKEN='TEST-x', MP_WEBHOOK_SECRET='secreto', BILLING_USD_ARS=1000, BILLING_ANNUAL_MONTHS=10)
HOOK = '/api/v1/billing/mercadopago/webhook/'


def signature(data_id, request_id, ts='1700000000', secret='secreto'):
    manifest = f'id:{data_id};request-id:{request_id};ts:{ts};'
    return f'ts={ts},v1={hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()}'


@override_settings(**MP)
class BillingTests(BaseAPITest):
    def setUp(self):
        self.owner = self.make_user('owner')
        self.admin = self.make_user('admin')
        self.org = self.make_org(self.owner)
        self.org.plan = plans.FREE
        self.org.save(update_fields=['plan'])
        self.add_member(self.org, self.admin, role=OrgRole.ADMIN)
        self.url = f'/api/v1/organizations/{self.org.id}/billing/'

    def checkout(self, plan='team', cycle='monthly', user=None, preapproval='pre-1'):
        self.as_user(user or self.owner)
        with mock.patch.object(mp, 'create_preapproval', return_value={'id': preapproval, 'init_point': 'https://mp/checkout'}) as m:
            return self.client.post(self.url, {'plan': plan, 'cycle': cycle}, format='json'), m

    def authorize(self, sub_id='pre-1', status='authorized'):
        sub = Subscription.objects.get(mp_preapproval_id=sub_id)
        with mock.patch.object(mp, 'cancel_preapproval') as cancel:
            services.apply_preapproval(sub, {'status': status, 'next_payment_date': '2027-01-03T10:00:00.000-03:00'})
        return cancel

    def test_prices_in_pesos(self):
        self.assertEqual(services.price_ars('shop', 'monthly'), Decimal('12000'))
        self.assertEqual(services.price_ars('team', 'annual'), Decimal('290000'))  # 10 meses

    def test_checkout_owner_only_and_amount(self):
        self.assertEqual(self.checkout(user=self.admin)[0].status_code, 403)
        res, m = self.checkout(plan='shop', cycle='annual')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['init_point'], 'https://mp/checkout')
        kwargs = m.call_args.kwargs
        self.assertEqual((kwargs['amount'], kwargs['months'], kwargs['payer_email']), (Decimal('120000'), 12, 'owner@test.com'))
        self.org.refresh_from_db()
        self.assertEqual(self.org.plan, 'free')  # recién al autorizarse
        self.assertEqual(self.checkout(plan='free')[0].status_code, 400)

    @override_settings(MP_ACCESS_TOKEN='')
    def test_disabled_without_credentials(self):
        self.assertEqual(self.checkout()[0].status_code, 400)
        self.as_user(self.admin)
        self.assertFalse(self.client.get(self.url).data['enabled'])

    def test_authorized_changes_plan_and_cancels_previous(self):
        self.checkout(plan='shop', preapproval='pre-1')
        self.authorize('pre-1')
        self.org.refresh_from_db()
        self.assertEqual(self.org.plan, 'shop')
        self.checkout(plan='team', preapproval='pre-2')
        cancel = self.authorize('pre-2')
        cancel.assert_called_once_with('pre-1')
        self.org.refresh_from_db()
        self.assertEqual(self.org.plan, 'team')
        self.assertEqual(Subscription.objects.get(mp_preapproval_id='pre-1').status, 'cancelled')
        self.assertEqual(AuditEvent.objects.filter(verb='org_plan_changed').count(), 2)

    def test_cancel(self):
        self.checkout()
        self.authorize()
        self.as_user(self.owner)
        with mock.patch.object(mp, 'cancel_preapproval') as cancel:
            res = self.client.post(f'{self.url}cancel/')
        self.assertEqual(res.status_code, 200)
        cancel.assert_called_once_with('pre-1')
        self.assertIsNone(res.data['subscription'])

    def test_webhook_requires_valid_signature(self):
        self.checkout()
        res = self.client.post(f'{HOOK}?type=subscription_preapproval&data.id=pre-1', {}, format='json',
                               HTTP_X_SIGNATURE=signature('pre-1', 'r1', secret='otro'), HTTP_X_REQUEST_ID='r1')
        self.assertEqual(res.status_code, 401)
        self.assertFalse(WebhookEvent.objects.exists())

    def test_webhook_activates_from_api_not_body(self):
        self.checkout()
        self.client.force_authenticate(user=None)
        with mock.patch.object(mp, 'get_preapproval', return_value={'id': 'pre-1', 'status': 'authorized'}) as get:
            res = self.client.post(f'{HOOK}?type=subscription_preapproval&data.id=pre-1', {'status': 'cancelled'}, format='json',
                                   HTTP_X_SIGNATURE=signature('pre-1', 'r1'), HTTP_X_REQUEST_ID='r1')
            dup = self.client.post(f'{HOOK}?type=subscription_preapproval&data.id=pre-1', {}, format='json',
                                   HTTP_X_SIGNATURE=signature('pre-1', 'r1'), HTTP_X_REQUEST_ID='r1')
        self.assertEqual((res.status_code, dup.data.get('duplicate')), (200, True))
        get.assert_called_once_with('pre-1')
        self.org.refresh_from_db()
        self.assertEqual(self.org.plan, 'team')

    def test_webhook_records_payment(self):
        self.checkout()
        self.authorize()
        data = {'id': 77, 'preapproval_id': 'pre-1', 'transaction_amount': 29000, 'payment': {'status': 'approved'},
                'date_created': '2026-12-03T10:00:00.000-03:00'}
        with mock.patch.object(mp, 'get_authorized_payment', return_value=data):
            res = self.client.post(f'{HOOK}?type=subscription_authorized_payment&data.id=77', {}, format='json',
                                   HTTP_X_SIGNATURE=signature('77', 'r2'), HTTP_X_REQUEST_ID='r2')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Payment.objects.get().status, 'approved')
        self.assertIsNotNone(Subscription.objects.get().last_payment_at)


@override_settings(**MP)
class AccountStateTests(BaseAPITest):
    """Prueba de 30 días, gracia de 7 días y solo lectura; cancelar pasa a Gratis al terminar lo pagado."""

    def setUp(self):
        self.owner = self.make_user('owner')
        self.org = self.make_org(self.owner)
        self.board = self.make_board(self.owner, self.org)['id']
        self.as_user(self.owner)

    def set(self, **fields):
        for k, v in fields.items():
            setattr(self.org, k, v)
        self.org.save()

    def write(self):
        return self.client.post(f'/api/v1/boards/{self.board}/tasks/', {'title': 'X'}, format='json')

    @override_settings(TRIAL_DAYS=30)
    def test_new_org_gets_team_trial_then_free(self):
        from datetime import timedelta

        from django.utils import timezone
        org = self.make_org(self.owner, name='Nueva')
        self.assertEqual((org.plan, plans.billing_state(org)), ('team', 'trial'))
        self.assertEqual(plans.plan_of(org).code, 'team')
        org.trial_ends_at = timezone.now() - timedelta(minutes=1)
        self.assertEqual((plans.billing_state(org), plans.plan_of(org).code), ('free', 'free'))

    def test_grace_then_read_only_then_pay(self):
        from datetime import timedelta

        from django.utils import timezone
        self.set(plan='team', paid_until=timezone.now() - timedelta(days=3))
        self.assertEqual(plans.billing_state(self.org), 'grace')
        self.assertEqual(self.write().status_code, 201)
        self.set(paid_until=timezone.now() - timedelta(days=8))
        self.assertEqual(plans.billing_state(self.org), 'read_only')
        res = self.write()
        self.assertEqual((res.status_code, res.data['detail'].code), (403, 'read_only'))
        self.assertEqual(self.client.get(f'/api/v1/boards/{self.board}/tasks/').status_code, 200)  # se puede ver
        self.assertEqual(self.client.post('/api/v1/boards/', {'organization': self.org.id, 'title': 'Y'}, format='json').status_code, 403)
        # Pagar de nuevo (mismo plan) está permitido y destraba.
        with mock.patch.object(mp, 'create_preapproval', return_value={'id': 'pre-9', 'init_point': 'https://mp/x'}):
            self.assertEqual(self.client.post(f'/api/v1/organizations/{self.org.id}/billing/', {'plan': 'team'}, format='json').status_code, 201)
        with mock.patch.object(mp, 'cancel_preapproval'):
            services.apply_preapproval(Subscription.objects.get(mp_preapproval_id='pre-9'), {'status': 'authorized'})
        self.org.refresh_from_db()
        self.assertEqual(plans.billing_state(self.org), 'active')
        self.assertEqual(self.write().status_code, 201)

    def test_read_only_can_switch_to_free(self):
        from datetime import timedelta

        from django.utils import timezone
        self.set(plan='team', paid_until=timezone.now() - timedelta(days=10))
        res = self.client.post(f'/api/v1/organizations/{self.org.id}/billing/cancel/')
        self.assertEqual(res.status_code, 200, res.data)
        self.org.refresh_from_db()
        self.assertEqual(plans.billing_state(self.org), 'free')
        self.assertEqual(self.write().status_code, 201)

    def test_cancel_keeps_plan_until_paid_until(self):
        from datetime import timedelta

        from django.utils import timezone
        self.set(plan='team', paid_until=timezone.now() + timedelta(days=10))
        Subscription.objects.create(organization=self.org, plan='team', status='authorized', amount_ars=1, payer_email='a@b.c', mp_preapproval_id='pre-5')
        with mock.patch.object(mp, 'cancel_preapproval'):
            self.client.post(f'/api/v1/organizations/{self.org.id}/billing/cancel/')
        self.org.refresh_from_db()
        self.assertEqual(plans.billing_state(self.org), 'active')
        self.assertEqual(plans.billing_state(self.org, timezone.now() + timedelta(days=11)), 'free')  # sin gracia

    def test_approved_payment_extends_one_cycle(self):
        from datetime import timedelta

        from django.utils import timezone
        sub = Subscription.objects.create(organization=self.org, plan='team', status='authorized', amount_ars=1, payer_email='a@b.c', mp_preapproval_id='pre-6')
        self.set(plan='team', paid_until=timezone.now() + timedelta(days=1))
        data = {'preapproval_id': 'pre-6', 'payment': {'status': 'approved'}, 'date_created': '2026-12-03T10:00:00.000-03:00'}
        with mock.patch.object(mp, 'get_authorized_payment', return_value=data):
            services.record_payment('88')
        self.org.refresh_from_db()
        self.assertEqual((self.org.paid_until.year, self.org.paid_until.month, self.org.paid_until.day), (2027, 1, 3))
        self.assertTrue(sub.payments.exists())

    def test_notices_sent_once(self):
        from datetime import timedelta

        from django.core import mail
        from django.utils import timezone

        from billing.notices import send_notices
        self.set(plan='team', paid_until=timezone.now() - timedelta(days=2))
        self.assertEqual(send_notices(), 1)
        self.assertEqual(send_notices(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('No pudimos cobrar', mail.outbox[0].subject)


class DailyTasksTests(BaseAPITest):
    def test_runs_all_and_reports_failures(self):
        from io import StringIO

        from django.core.management import call_command
        out = StringIO()
        call_command('tareas_diarias', stdout=out)
        self.assertIn('enviar_resumen_diario', out.getvalue())
        with mock.patch('billing.management.commands.revisar_cobros.send_notices', side_effect=RuntimeError('caído')), self.assertRaises(SystemExit):
            call_command('tareas_diarias', stdout=StringIO(), stderr=StringIO())


@override_settings(**MP, BILLING_PRICE_NOTICE_DAYS=30)
class PriceUpdateTests(BaseAPITest):
    def setUp(self):
        owner = self.make_user('owner')
        self.org = self.make_org(owner)
        self.sub = Subscription.objects.create(organization=self.org, plan='shop', status='authorized',
                                               amount_ars=Decimal('12000'), payer_email='a@b.c', mp_preapproval_id='pre-1')

    def test_no_changes_at_same_rate(self):
        from billing import prices
        self.assertEqual(prices.changes(), [])

    @override_settings(BILLING_USD_ARS=1500)
    def test_raise_is_announced_and_applied_after_notice(self):
        from datetime import timedelta

        from django.core import mail
        from django.utils import timezone

        from billing import prices
        self.assertEqual(prices.schedule(), 1)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.new_amount_ars, Decimal('18000'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(prices.schedule(), 0)  # no se repite
        with mock.patch.object(mp, 'update_amount') as update:
            self.assertEqual(prices.apply_due(), (0, 0))  # todavía no rige
            self.assertEqual(prices.apply_due(timezone.now() + timedelta(days=31)), (1, 0))
        update.assert_called_once_with('pre-1', Decimal('18000'))
        self.sub.refresh_from_db()
        self.assertEqual((self.sub.amount_ars, self.sub.new_amount_ars), (Decimal('18000'), None))

    @override_settings(BILLING_USD_ARS=800)
    def test_decrease_applies_now_without_email(self):
        from django.core import mail

        from billing import prices
        prices.schedule()
        with mock.patch.object(mp, 'update_amount'):
            self.assertEqual(prices.apply_due(), (1, 0))
        self.assertEqual(len(mail.outbox), 0)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.amount_ars, Decimal('9600'))

    @override_settings(BILLING_USD_ARS=1500)
    def test_failure_retries_and_cancelled_drops_change(self):
        from datetime import timedelta

        from django.utils import timezone

        from billing import prices
        prices.schedule()
        later = timezone.now() + timedelta(days=31)
        with mock.patch.object(mp, 'update_amount', side_effect=mp.MercadoPagoError('x')):
            self.assertEqual(prices.apply_due(later), (0, 1))
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.amount_ars, Decimal('12000'))
        Subscription.objects.filter(pk=self.sub.pk).update(status='cancelled')
        self.assertEqual(prices.apply_due(later), (0, 0))
        self.sub.refresh_from_db()
        self.assertIsNone(self.sub.new_amount_ars)


@override_settings(MP_ACCESS_TOKEN='', BILLING_USD_ARS=0, BILLING_SIMULATE=True)
class SimulatedBillingTests(BaseAPITest):
    def test_choosing_a_plan_activates_it_without_mercadopago(self):
        owner = self.make_user('owner')
        org = self.make_org(owner)
        self.as_user(owner)
        with mock.patch.object(mp, 'create_preapproval') as create:
            res = self.client.post(f'/api/v1/organizations/{org.id}/billing/', {'plan': 'shop', 'cycle': 'monthly'}, format='json')
        self.assertEqual((res.status_code, res.data['simulated']), (201, True))
        create.assert_not_called()
        org.refresh_from_db()
        self.assertEqual((org.plan, plans.billing_state(org)), ('shop', 'active'))
        self.assertEqual(Subscription.objects.get().amount_ars, Decimal('12000'))
        self.assertTrue(self.client.get(f'/api/v1/organizations/{org.id}/billing/').data['simulated'])


@override_settings(**MP)
class MercadoPagoErrorTests(BaseAPITest):
    def test_rejection_reason_is_shown(self):
        owner = self.make_user('owner')
        org = self.make_org(owner)
        self.as_user(owner)
        err = mp.MercadoPagoError('Mercado Pago respondió 400.', 'Invalid back_url')
        with mock.patch.object(mp, 'create_preapproval', side_effect=err):
            res = self.client.post(f'/api/v1/organizations/{org.id}/billing/', {'plan': 'team'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('Invalid back_url', str(res.data['detail']))
        self.assertFalse(Subscription.objects.exists())


class CheckoutReasonTests(BaseAPITest):
    def test_reason_fits_mercadopago_limit(self):
        owner = self.make_user('owner')
        org = self.make_org(owner, name='Distribuidora de Bebidas y Golosinas del Centro Sociedad Anónima')
        for code in ('shop', 'team', 'enterprise'):
            for cycle in ('monthly', 'annual'):
                reason = services.checkout_reason(plans.PLANS[code], cycle, org)
                self.assertLessEqual(len(reason), 60, reason)
                self.assertIn(plans.PLANS[code].name, reason)
