"""Avisos que nacen en otra parte de la página."""

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse

from reclamos.models import Reclamo

from . import avisos
from .models import AvisoPersonal


@receiver(post_save, sender=Reclamo)
def avisar_reclamo_nuevo(sender, instance, created, **kwargs):
    """La tienda recibe una hoja de reclamación: aviso en su bandeja (además del correo de siempre)."""
    if not created or instance.tienda is None:
        return
    avisos.crear(
        instance.tienda.usuario, AvisoPersonal.Tipo.RECLAMO, f"reclamo:{instance.pk}",
        f"Nueva hoja de reclamación N.° {instance.codigo}",
        f"Respóndela a más tardar el {instance.vence:%d/%m/%Y}.",
        reverse("reclamos:tienda_detalle", args=[instance.pk]), "Ver reclamo",
    )
