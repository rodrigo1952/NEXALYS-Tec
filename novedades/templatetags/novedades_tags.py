from django import template
from django.utils import timezone
from django.utils.html import format_html

register = template.Library()


@register.simple_tag(takes_context=True)
def chip_nuevo(context, lugar):
    """Chip «✨ Nuevo» junto a una entrada del menú, si una novedad reciente lo activó para esta persona."""
    if lugar in context.get("chips_nuevo", ()):
        return format_html('<span class="chip-nuevo" title="{}"><i class="bi bi-stars" aria-hidden="true"></i> Nuevo</span>',
                           "Hay algo nuevo en esta sección")
    return ""


@register.filter
def hace(fecha):
    """«Ahora», «Hace 5 min», «Hace 2 h», «Hace 3 días» o la fecha (dd/mm/aaaa) si pasó más de una semana."""
    if not fecha:
        return ""
    segundos = (timezone.now() - fecha).total_seconds()
    if segundos < 60:
        return "Ahora"
    if segundos < 3600:
        return f"Hace {int(segundos // 60)} min"
    if segundos < 86400:
        return f"Hace {int(segundos // 3600)} h"
    dias = int(segundos // 86400)
    if dias == 1:
        return "Hace 1 día"
    if dias < 7:
        return f"Hace {dias} días"
    return timezone.localtime(fecha).strftime("%d/%m/%Y")
