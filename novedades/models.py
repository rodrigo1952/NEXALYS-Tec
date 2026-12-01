"""
Bandeja de «Novedades» (dic 2026): la campanita de la cabecera.

Tres tablas:
- Novedad: lo que publica el administrador desde la consola (UNA fila, compartida por todos).
- Lectura: lo que hizo cada persona con cada novedad (la leyó, la quitó de su bandeja, vio el chip
  «Nuevo» o la ventanita). Se crea solo cuando hace algo; borrar su bandeja NO borra la novedad.
- AvisoPersonal: avisos automáticos de cada persona (un favorito bajó de precio, ofertas vencidas,
  una hoja de reclamación nueva). Son solo suyos: al quitarlos se borran de verdad (limpieza.py).

Al eliminar una cuenta se borran sus lecturas y avisos (CASCADE), como pide la Ley 29733.
"""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from . import destinos

DIAS_EN_BANDEJA = 180        # las novedades de más de 6 meses salen de la bandeja (la consola las sigue mostrando)
DIAS_CHIP = 14               # el chip «Nuevo» dura como máximo 14 días
DIAS_VENTANITA = 30          # la ventanita «¿Qué hay de nuevo?» solo para novedades de los últimos 30 días
MAX_CHIPS_ACTIVOS = 2        # para que el chip no pierda fuerza


class Novedad(models.Model):
    class Tipo(models.TextChoices):
        NUEVO = "nuevo", "Nuevo"
        MEJORA = "mejora", "Mejora"
        ARREGLO = "arreglo", "Arreglo"
        PROXIMO = "proximo", "Próximo cambio"
        RETIRADO = "retirado", "Retirado"

    class Publico(models.TextChoices):
        TODOS = "todos", "Todos"
        TIENDAS = "tiendas", "Solo tiendas"
        CLIENTES = "clientes", "Solo clientes"

    titulo = models.CharField("título", max_length=70)
    texto = models.CharField("explicación corta", max_length=160)
    tipo = models.CharField("tipo", max_length=10, choices=Tipo.choices, default=Tipo.NUEVO)
    publico = models.CharField("¿a quién?", max_length=10, choices=Publico.choices, default=Publico.TODOS)
    destino = models.CharField("lleva a…", max_length=30, blank=True)  # clave de destinos.DESTINOS
    texto_boton = models.CharField("texto del botón", max_length=40, blank=True)
    chip_nuevo = models.BooleanField("mostrar el chip «Nuevo» en esa sección", default=False)
    destacada = models.BooleanField("destacada (ventanita «¿Qué hay de nuevo?»)", default=False)
    publicada_el = models.DateTimeField("publicada el", default=timezone.now)
    retirada_el = models.DateTimeField("retirada el", null=True, blank=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="publicada por",
    )

    class Meta:
        ordering = ["-publicada_el", "-pk"]
        verbose_name = "novedad"
        verbose_name_plural = "novedades"

    def __str__(self):
        return self.titulo

    @property
    def retirada(self):
        return self.retirada_el is not None

    @property
    def url_destino(self):
        return destinos.url(self.destino)

    @property
    def boton(self):
        return destinos.texto_boton(self.destino, self.texto_boton) if self.url_destino else ""

    @property
    def chip_vigente(self):
        """El chip «Nuevo» todavía se muestra (a quien no entró a esa sección)."""
        return (
            self.chip_nuevo and not self.retirada and bool(destinos.lugares_del_chip(self.destino))
            and self.publicada_el > timezone.now() - timedelta(days=DIAS_CHIP)
        )


class Lectura(models.Model):
    novedad = models.ForeignKey(Novedad, on_delete=models.CASCADE, related_name="lecturas")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lecturas_novedades")
    leida_el = models.DateTimeField("leída el", null=True, blank=True)
    oculta_el = models.DateTimeField("quitada de su bandeja el", null=True, blank=True)
    chip_visto_el = models.DateTimeField("entró a la sección el", null=True, blank=True)
    ventanita_vista_el = models.DateTimeField("vio la ventanita el", null=True, blank=True)

    class Meta:
        verbose_name = "lectura"
        verbose_name_plural = "lecturas"
        constraints = [models.UniqueConstraint(fields=["novedad", "usuario"], name="lectura_unica_por_usuario")]

    def __str__(self):
        return f"{self.usuario} · {self.novedad}"


class AvisoPersonal(models.Model):
    class Tipo(models.TextChoices):
        FAVORITO = "favorito", "Mis favoritos"
        OFERTAS_VENCIDAS = "ofertas_vencidas", "Ofertas vencidas"
        RECLAMO = "reclamo", "Libro de Reclamaciones"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="avisos")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    titulo = models.CharField("título", max_length=120)
    texto = models.CharField("texto", max_length=200, blank=True)
    url = models.CharField("dirección del botón", max_length=200, blank=True)  # solo direcciones de la página (/…)
    texto_boton = models.CharField("texto del botón", max_length=40, blank=True)
    clave = models.CharField("clave", max_length=80)  # evita repetir el mismo aviso
    creado_el = models.DateTimeField("creado el", default=timezone.now)
    leido_el = models.DateTimeField("leído el", null=True, blank=True)
    oculto_el = models.DateTimeField("quitado de la bandeja el", null=True, blank=True)

    class Meta:
        ordering = ["-creado_el", "-pk"]
        verbose_name = "aviso personal"
        verbose_name_plural = "avisos personales"
        constraints = [models.UniqueConstraint(fields=["usuario", "clave"], name="aviso_unico_por_clave")]

    def __str__(self):
        return f"{self.usuario} · {self.titulo}"

    @property
    def url_segura(self):
        """Solo direcciones dentro de la página."""
        return self.url if self.url.startswith("/") and not self.url.startswith("//") else ""
