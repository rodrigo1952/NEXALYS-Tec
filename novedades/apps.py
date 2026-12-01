from django.apps import AppConfig


class NovedadesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "novedades"
    verbose_name = "Novedades"

    def ready(self):
        # Avisos automáticos que nacen de otras partes de la página (p. ej. una hoja de reclamación nueva).
        from . import senales  # noqa: F401
