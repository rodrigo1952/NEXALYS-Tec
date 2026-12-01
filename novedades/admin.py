from django.contrib import admin

from .models import AvisoPersonal, Lectura, Novedad


@admin.register(Novedad)
class NovedadAdmin(admin.ModelAdmin):
    list_display = ("titulo", "tipo", "publico", "destino", "chip_nuevo", "destacada", "publicada_el", "retirada_el")
    list_filter = ("tipo", "publico", "destacada")
    search_fields = ("titulo", "texto")


@admin.register(Lectura)
class LecturaAdmin(admin.ModelAdmin):
    list_display = ("novedad", "usuario", "leida_el", "oculta_el", "chip_visto_el", "ventanita_vista_el")
    list_filter = ("novedad",)


@admin.register(AvisoPersonal)
class AvisoPersonalAdmin(admin.ModelAdmin):
    list_display = ("usuario", "tipo", "titulo", "creado_el", "leido_el", "oculto_el")
    list_filter = ("tipo",)
    search_fields = ("titulo", "usuario__username")
