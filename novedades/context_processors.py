"""
Para la campanita en todas las páginas:
- novedades_sin_leer: el número rojo.
- novedades_recientes: lo último de la bandeja (se ve al tocar la campanita).
- chips_nuevo: entradas del menú con el chip «Nuevo» (etiqueta {% chip_nuevo %}).
- novedad_ventanita: la novedad destacada para la ventanita «¿Qué hay de nuevo?» (una sola vez).
- novedades_deshacer: lo que se acaba de quitar de la bandeja (aviso con «Deshacer»).
"""

from . import avisos, bandeja, limpieza

RECIENTES = 5
# Páginas donde no sale la ventanita (hay algo más importante que hacer ahí).
SIN_VENTANITA = {"login", "privacidad_aceptar", "clave_temporal"}


def novedades(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    limpieza.limpiar_una_vez_al_dia()
    avisos.revisar(request)

    coincidencia = getattr(request, "resolver_match", None)
    vista = coincidencia.url_name if coincidencia else ""
    en_bandeja = coincidencia is not None and coincidencia.namespace == "novedades" and vista == "lista"
    # Pedidos de JavaScript (pedazos de página): no deben «gastar» la ventanita, que sale una sola vez.
    parcial = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    deshacer = None
    if request.session.pop(bandeja.CLAVE_AVISO_DESHACER, False):
        deshacer = bandeja.para_deshacer(request)
    return {
        "novedades_sin_leer": bandeja.sin_leer(user),
        "novedades_recientes": bandeja.items(user, limite=RECIENTES),
        "chips_nuevo": bandeja.chips_para(user),
        "novedad_ventanita": None if (vista in SIN_VENTANITA or en_bandeja or parcial) else bandeja.ventanita_para(user),
        "novedades_deshacer": deshacer,
    }
