"""Aplica la retención de datos de cada organización (para correr una vez por día, p. ej. con cron)."""
from django.core.management.base import BaseCommand

from workspaces.audit import purge
from workspaces.models import Organization


class Command(BaseCommand):
    help = 'Borra la actividad, la auditoría y los avisos más viejos que la retención de cada organización.'

    def handle(self, *args, **options):
        total = 0
        for org in Organization.objects.filter(retention_days__isnull=False):
            total += purge(org)
        self.stdout.write(self.style.SUCCESS(f'Registros borrados: {total}'))
