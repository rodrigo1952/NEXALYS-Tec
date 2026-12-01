"""
Para que la base de datos no crezca sin fin (se ejecuta sola una vez al día, ver context_processors.py):
- Avisos personales que la persona quitó de su bandeja: se borran de verdad pasada 1 hora
  (antes se puede «Deshacer»).
- Avisos personales ya leídos de hace más de 90 días: se borran.
Las novedades de la página no se borran solas: a los 6 meses salen de la bandeja, pero el
administrador las sigue viendo en la consola.
"""

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import AvisoPersonal

DIAS_AVISOS_LEIDOS = 90


def limpiar(ahora=None):
    ahora = ahora or timezone.now()
    quitados, _ = AvisoPersonal.objects.filter(oculto_el__lt=ahora - timedelta(hours=1)).delete()
    viejos, _ = AvisoPersonal.objects.filter(
        leido_el__isnull=False, creado_el__lt=ahora - timedelta(days=DIAS_AVISOS_LEIDOS)
    ).delete()
    return quitados + viejos


def limpiar_una_vez_al_dia():
    if cache.add(f"novedades:limpieza:{timezone.localdate().isoformat()}", True, 60 * 60 * 25):
        limpiar()
