"""
Las tareas programadas de una vez por día, en un solo comando (un único cron):
retención de datos, avisos de cobro, cambios de precio programados y resumen diario por email. Si una falla, las demás corren igual.
En Render: Cron Job con la misma imagen, comando `python manage.py tareas_diarias`, horario `0 11 * * *`
(8:00 de Argentina).
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand

TASKS = ['purge_retention', 'revisar_cobros', 'aplicar_precios', 'enviar_resumen_diario']


class Command(BaseCommand):
    help = 'Corre las tareas diarias: retención, avisos de cobro y resumen diario por email.'

    def handle(self, *args, **options):
        failed = []
        for name in TASKS:
            self.stdout.write(f'- {name}')
            try:
                call_command(name, stdout=self.stdout)
            except Exception as e:  # noqa: BLE001 — una tarea caída no frena a las otras
                failed.append(name)
                self.stderr.write(f'  falló: {e}')
        if failed:
            raise SystemExit(f'Fallaron: {", ".join(failed)}')  # el cron lo marca como error
