"""Muestra (o con --aplicar, programa) el cambio de precio de las suscripciones activas."""
from django.core.management.base import BaseCommand

from billing import prices


class Command(BaseCommand):
    help = 'Compara el precio de cada suscripción activa con el de hoy (BILLING_USD_ARS). --aplicar lo programa y avisa.'

    def add_arguments(self, parser):
        parser.add_argument('--aplicar', action='store_true', help='Programar los cambios y avisar a los propietarios.')

    def handle(self, *args, **options):
        pending = prices.changes()
        for sub, new in pending:
            self.stdout.write(f'{sub.organization.name} · {sub.plan} {sub.cycle}: {sub.amount_ars} -> {new}')
        if not pending:
            self.stdout.write('No hay cambios de precio.')
            return
        if options['aplicar']:
            self.stdout.write(f'Programados: {prices.schedule()}')
            done, failed = prices.apply_due()  # las bajas rigen ya
            self.stdout.write(f'Aplicados ahora: {done} · con error: {failed}')
        else:
            self.stdout.write('Nada cambió. Para programarlos: python manage.py actualizar_precios --aplicar')
