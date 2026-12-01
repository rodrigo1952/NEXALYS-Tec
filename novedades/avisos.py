"""
Avisos personales automáticos (nadie los escribe):
- Cliente: un favorito bajó de precio o volvió a tener stock (lo mismo que cuenta el número de «Mis favoritos»).
- Tienda: tiene ofertas vencidas (un aviso por día como máximo, solo si vence una oferta nueva).
- Tienda: le llegó una hoja del Libro de Reclamaciones (senales.py).

Cada aviso tiene una «clave»: si ya existe uno con esa clave, no se repite.
"""

from datetime import datetime, time

from django.db.models import F, Max, Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone

from catalogo.templatetags.formato import soles

from .models import AvisoPersonal
from .roles import perfil

CLAVE_REVISION = "novedades_revisado"
MINUTOS_ENTRE_REVISIONES = 5


def _corto(texto, largo=60):
    return texto if len(texto) <= largo else texto[: largo - 1].rstrip() + "…"


def crear(usuario, tipo, clave, titulo, texto="", url="", boton=""):
    aviso, _ = AvisoPersonal.objects.get_or_create(
        usuario=usuario, clave=clave[:80],
        defaults={"tipo": tipo, "titulo": titulo[:120], "texto": texto[:200], "url": url[:200], "texto_boton": boton[:40]},
    )
    return aviso


def favoritos(user):
    from catalogo.models import precio_actual_expr
    from favoritos.models import Favorito

    cambiados = (
        Favorito.objects.filter(
            usuario=user, producto__activo=True, producto__oculto_por_admin=False, producto__tienda__estado="activa",
        )
        .annotate(precio_actual=precio_actual_expr("producto__"))
        .filter(Q(precio_actual__lt=F("precio_visto")) | Q(agotado_visto=True, producto__stock__gt=0))
        .select_related("producto")
    )
    for favorito in cambiados:
        producto = favorito.producto
        url = reverse("catalogo:detalle", args=[producto.pk])
        if favorito.precio_actual < favorito.precio_visto:
            crear(
                user, AvisoPersonal.Tipo.FAVORITO, f"fav{favorito.pk}:p{favorito.precio_actual}",
                f"«{_corto(producto.nombre)}» bajó de precio",
                f"Ahora cuesta {soles(favorito.precio_actual)} (antes {soles(favorito.precio_visto)}).", url, "Ver producto",
            )
        else:
            marca = int(producto.repuesto_el.timestamp()) if producto.repuesto_el else 0
            crear(
                user, AvisoPersonal.Tipo.FAVORITO, f"fav{favorito.pk}:s{marca}",
                f"«{_corto(producto.nombre)}» volvió a tener stock",
                "Ya puedes escribirle a la tienda para comprarlo.", url, "Ver producto",
            )


def ofertas_vencidas(user, tienda):
    from catalogo.models import Producto, q_oferta_vencida

    vencidas = Producto.objects.filter(q_oferta_vencida(), tienda=tienda)
    ultima = vencidas.aggregate(ultima=Max("oferta_hasta"))["ultima"]
    if ultima is None:
        return
    clave = f"vencidas:{ultima.isoformat()}"
    if AvisoPersonal.objects.filter(usuario=user, clave=clave).exists():
        return
    inicio_de_hoy = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))
    if AvisoPersonal.objects.filter(
        usuario=user, tipo=AvisoPersonal.Tipo.OFERTAS_VENCIDAS, creado_el__gte=inicio_de_hoy
    ).exists():
        return  # como máximo un aviso por día
    total = vencidas.count()
    primero = vencidas.order_by("-oferta_hasta", Lower("nombre")).first()
    resto = f" y {total - 1} producto{'s' if total > 2 else ''} más" if total > 1 else ""
    crear(
        user, AvisoPersonal.Tipo.OFERTAS_VENCIDAS, clave,
        "1 oferta vencida" if total == 1 else f"{total} ofertas vencidas",
        f"Tus clientes ya ven el precio normal en «{_corto(primero.nombre, 50)}»{resto}.",
        reverse("catalogo:mis_productos") + "?ver=oferta_vencida", "Revisar",
    )


def revisar(request):
    """Crea los avisos que falten. Se revisa como máximo cada 5 minutos por sesión (no en cada página)."""
    ahora = timezone.now()
    ultima = request.session.get(CLAVE_REVISION)
    if ultima and ahora.timestamp() - ultima < MINUTOS_ENTRE_REVISIONES * 60:
        return
    request.session[CLAVE_REVISION] = ahora.timestamp()
    user = request.user
    datos = perfil(user)
    if datos.es_cliente:
        favoritos(user)
    if datos.tienda is not None:
        ofertas_vencidas(user, datos.tienda)
