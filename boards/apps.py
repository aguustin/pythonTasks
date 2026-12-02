from django.apps import AppConfig


class BoardsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'boards'
    verbose_name = 'Tableros'

    def ready(self):
        # Registra la señal que borra el archivo guardado al borrar un adjunto (o su tarea/proyecto).
        from boards import attachments  # noqa: F401
