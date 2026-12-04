"""
Configuración de Django para el backend de Velatrix.

Todo lo sensible o dependiente del entorno se lee de variables de entorno.
Ver README.md para la lista completa.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Se aceptan ambas ubicaciones del .env (raíz o tasksManager/).
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR / 'tasksManager' / '.env')


def env_list(name, default=''):
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


# -----------------------------------------------------------------------------
# Seguridad
# -----------------------------------------------------------------------------
DEBUG = os.environ.get('DEBUG', 'False') == 'True'

SECRET_KEY = os.environ.get('SECRET_KEY') or os.environ.get('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'dev-only-insecure-key-no-usar-en-produccion'
    else:
        raise ImproperlyConfigured('Falta la variable de entorno SECRET_KEY.')

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', '127.0.0.1,localhost')

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # Render ya fuerza HTTPS en su proxy; se pueden activar acá si el hosting no lo hace.
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'False') == 'True'
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '0'))

# -----------------------------------------------------------------------------
# Aplicaciones
# -----------------------------------------------------------------------------
CLOUDINARY_ENABLED = bool(os.environ.get('CLOUD_NAME'))

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'accounts',
    'workspaces',
    'boards',
    'notifications',
    'integrations',
    'billing',
]
if CLOUDINARY_ENABLED:
    INSTALLED_APPS += ['cloudinary_storage', 'cloudinary']

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'tasksManager.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'tasksManager.wsgi.application'

# -----------------------------------------------------------------------------
# Base de datos — PostgreSQL si hay DATABASE_URL, si no SQLite local
# -----------------------------------------------------------------------------
_DATABASE_URL = os.environ.get('DATABASE_URL')
DATABASES = {
    'default': dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}',
        conn_max_age=600,
        ssl_require=bool(_DATABASE_URL) and os.environ.get('DATABASE_SSL', 'True') == 'True',
    )
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# -----------------------------------------------------------------------------
# Usuarios y contraseñas
# -----------------------------------------------------------------------------
AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
if TESTING:
    # Hash rápido solo para tests (el de producción es lento a propósito).
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Plan de las organizaciones nuevas (workspaces.plans). En los tests, Empresa: así cada test prueba
# su función sin chocar con límites; los límites se prueban en tests/test_plans.py.
DEFAULT_ORG_PLAN = 'enterprise' if TESTING else os.environ.get('DEFAULT_ORG_PLAN', 'free')
# Días de prueba gratis del plan Equipo para las organizaciones nuevas (0 = sin prueba; en tests, sin prueba).
TRIAL_DAYS = 0 if TESTING else int(os.environ.get('TRIAL_DAYS', '30'))

# -----------------------------------------------------------------------------
# Internacionalización
# -----------------------------------------------------------------------------
LANGUAGE_CODE = 'es'
TIME_ZONE = os.environ.get('TIME_ZONE', 'America/Argentina/Buenos_Aires')
USE_I18N = True
USE_TZ = True

# -----------------------------------------------------------------------------
# Archivos estáticos y subidos
# -----------------------------------------------------------------------------
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT') or BASE_DIR / 'media')  # archivos subidos si no hay Cloudinary

STORAGES = {
    'default': {
        'BACKEND': (
            'cloudinary_storage.storage.MediaCloudinaryStorage'
            if CLOUDINARY_ENABLED
            else 'django.core.files.storage.FileSystemStorage'
        ),
    },
    'staticfiles': {
        'BACKEND': (
            'django.contrib.staticfiles.storage.StaticFilesStorage'
            if DEBUG
            else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
        ),
    },
}

CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUD_NAME'),
    'API_KEY': os.environ.get('CLOUD_API_KEY'),
    'API_SECRET': os.environ.get('CLOUD_API_SECRET'),
}

MAX_UPLOAD_IMAGE_MB = 5
MAX_UPLOAD_ATTACHMENT_MB = int(os.environ.get('MAX_UPLOAD_ATTACHMENT_MB', '10'))

# Avisos push (Web Push). Generar con: python manage.py generar_claves_push. Sin claves, no hay push.
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:soporte@velatrix.com')

# -----------------------------------------------------------------------------
# CORS
# -----------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:3000,http://127.0.0.1:3000' if DEBUG else '',
)

# URL pública del frontend — se usa para armar los links de invitación.
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:3000').rstrip('/')

# -----------------------------------------------------------------------------
# Django REST Framework + JWT
# -----------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'accounts.sessions.SessionJWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'DEFAULT_PAGINATION_CLASS': 'tasksManager.pagination.StandardPagination',
    # Solo limita las vistas que declaran `throttle_scope`. Identifica por la IP real del
    # usuario, reenviada por el BFF (tasksManager.client_ip).
    'DEFAULT_THROTTLE_CLASSES': (
        'tasksManager.client_ip.ClientIPScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'auth': os.environ.get('THROTTLE_AUTH', '10/min'),
        'invitation': os.environ.get('THROTTLE_INVITATION', '30/min'),
        'password_reset': os.environ.get('THROTTLE_PASSWORD_RESET', '10/hour'),
        'password_reset_email': os.environ.get('THROTTLE_PASSWORD_RESET_EMAIL', '3/hour'),
        'calendar': os.environ.get('THROTTLE_CALENDAR', '60/hour'),
    },
}
if DEBUG:
    REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] += ('rest_framework.renderers.BrowsableAPIRenderer',)
if TESTING:
    REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'] = {
        scope: '1000/min' for scope in REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']
    }

SIMPLE_JWT = {
    # Access corto; el refresh rota con el uso y vence tras 7 días sin actividad (D24).
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.environ.get('JWT_ACCESS_MINUTES', '10'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.environ.get('JWT_REFRESH_DAYS', '7'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# Límite absoluto de una sesión desde el login, aunque se siga usando (D24).
SESSION_ABSOLUTE_DAYS = int(os.environ.get('SESSION_ABSOLUTE_DAYS', '30'))

# Secreto compartido con el BFF (servidor de Next.js). Solo con este secreto la API confía
# en la IP del usuario que reenvía el BFF. Vacío = no se confía en ninguna IP reenviada.
BFF_SHARED_SECRET = os.environ.get('BFF_SHARED_SECRET', '')

# -----------------------------------------------------------------------------
# Correo (transaccional y avisos). Orden: Resend si hay RESEND_API_KEY; si no, SMTP si hay
# EMAIL_HOST (cualquier proveedor); si no, los correos se escriben en la consola.
# -----------------------------------------------------------------------------
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'true').lower() == 'true'
EMAIL_TIMEOUT = 15
if RESEND_API_KEY:
    EMAIL_BACKEND = 'tasksManager.email_backends.ResendEmailBackend'
elif EMAIL_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = os.environ.get('EMAIL_FROM', 'Velatrix One · Projects <no-reply@localhost>')
EMAIL_REPLY_TO = os.environ.get('EMAIL_REPLY_TO', '')
# En segundo plano después del commit; en tests, inmediato.
EMAIL_ASYNC = not TESTING
PASSWORD_RESET_MINUTES = 60

# -----------------------------------------------------------------------------
# Reglas de negocio
# -----------------------------------------------------------------------------
BOARD_MAX_COLUMNS = 6
INVITATION_EXPIRATION_DAYS = 7

# -----------------------------------------------------------------------------
# Cobro de planes con Mercado Pago (billing). Sin MP_ACCESS_TOKEN el cobro queda desactivado.
# Las credenciales de prueba (TEST- o APP_USR-, según la cuenta) = sandbox. La clave secreta del webhook se copia del panel de
# Mercado Pago (Tus integraciones → Webhooks) y la URL a configurar es <API>/api/v1/billing/mercadopago/webhook/.
# -----------------------------------------------------------------------------
MP_ACCESS_TOKEN = os.environ.get('MP_ACCESS_TOKEN', '')
MP_WEBHOOK_SECRET = os.environ.get('MP_WEBHOOK_SECRET', '')
MP_API_URL = os.environ.get('MP_API_URL', 'https://api.mercadopago.com').rstrip('/')
# Cotización para pasar los precios de referencia (USD) a pesos. Vacía = cobro desactivado.
BILLING_USD_ARS = float(os.environ.get('BILLING_USD_ARS', '0') or 0)
# Meses que se cobran en el plan anual (10 = dos meses gratis).
# Desarrollo sin Mercado Pago: elegir un plan lo activa al instante, sin cobrar (nunca en producción:
# exige DEBUG y que no haya MP_ACCESS_TOKEN). Usa una cotización de ejemplo si falta BILLING_USD_ARS.
BILLING_SIMULATE = DEBUG and not TESTING and not MP_ACCESS_TOKEN and os.environ.get('BILLING_SIMULATE', 'True') == 'True'
BILLING_ANNUAL_MONTHS = int(os.environ.get('BILLING_ANNUAL_MONTHS', '10'))
# Días de aviso antes de que rija un aumento de precio en las suscripciones activas.
BILLING_PRICE_NOTICE_DAYS = int(os.environ.get('BILLING_PRICE_NOTICE_DAYS', '30'))
