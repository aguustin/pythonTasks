"""Manda el resumen diario por email. Correr una vez por día con cron (por ejemplo, 8:00)."""
from django.core.management.base import BaseCommand

from accounts.models import User
from notifications.email import send_digest


class Command(BaseCommand):
    help = 'Envía el resumen diario por email a quienes lo tienen activado.'

    def handle(self, *args, **options):
        sent = 0
        for user in User.objects.filter(is_active=True, email_digest=True).iterator():
            sent += bool(send_digest(user))
        self.stdout.write(f'Resúmenes enviados: {sent}')
