"""Genera el par de claves VAPID para los avisos push: copialas al .env (una sola vez por instalación)."""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.core.management.base import BaseCommand


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


class Command(BaseCommand):
    help = 'Genera VAPID_PUBLIC_KEY y VAPID_PRIVATE_KEY para los avisos push.'

    def handle(self, *args, **options):
        key = ec.generate_private_key(ec.SECP256R1())
        private = key.private_numbers().private_value.to_bytes(32, 'big')
        public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.stdout.write('Agregá estas líneas al .env del backend (no las subas a git; si cambian, cada')
        self.stdout.write('dispositivo tiene que volver a activar los avisos):\n')
        self.stdout.write(f'VAPID_PUBLIC_KEY={b64(public)}')
        self.stdout.write(f'VAPID_PRIVATE_KEY={b64(private)}')
        self.stdout.write('VAPID_SUBJECT=mailto:soporte@tu-dominio.com')
