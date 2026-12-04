"""Avisos de cobro (prueba, pago vencido, solo lectura). Correr una vez por día con cron."""
from django.core.management.base import BaseCommand

from billing.notices import send_notices


class Command(BaseCommand):
    help = 'Envía los avisos de la cuenta a los propietarios (una sola vez cada uno).'

    def handle(self, *args, **options):
        self.stdout.write(f'Organizaciones avisadas: {send_notices()}')
