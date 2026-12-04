"""Aplica en Mercado Pago los cambios de precio que ya rigen (lo corre tareas_diarias)."""
from django.core.management.base import BaseCommand

from billing import prices


class Command(BaseCommand):
    help = 'Cambia el monto en Mercado Pago de las suscripciones cuyo precio nuevo ya rige.'

    def handle(self, *args, **options):
        done, failed = prices.apply_due()
        self.stdout.write(f'Precios aplicados: {done} · con error: {failed}')
        if failed:
            raise SystemExit('Algunos cambios de precio fallaron; se reintentan mañana.')
