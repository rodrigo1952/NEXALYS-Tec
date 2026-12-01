"""
Lo que ve cada persona en su bandeja: novedades de la página + sus avisos personales, juntos y
del más nuevo al más viejo. También: leídas, quitar, vaciar, deshacer, chip «Nuevo» y ventanita.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from . import destinos
from .models import DIAS_CHIP, DIAS_EN_BANDEJA, DIAS_VENTANITA, AvisoPersonal, Lectura, Novedad
from .roles import perfil

NOVEDAD, AVISO = "n", "a"

ICONOS_NOVEDAD = {
    Novedad.Tipo.NUEVO: "stars",
    Novedad.Tipo.MEJORA: "arrow-up-circle",
    Novedad.Tipo.ARREGLO: "wrench-adjustable",
    Novedad.Tipo.PROXIMO: "calendar-event",
    Novedad.Tipo.RETIRADO: "archive",
}
ICONOS_AVISO = {
    AvisoPersonal.Tipo.FAVORITO: ("heart", "favorito", "Favoritos"),
    AvisoPersonal.Tipo.OFERTAS_VENCIDAS: ("exclamation-triangle", "alerta", "Tu tienda"),
    AvisoPersonal.Tipo.RECLAMO: ("journal-text", "alerta", "Tu tienda"),
}


@dataclass
class Item:
    clase: str          # NOVEDAD o AVISO
    pk: int
    titulo: str
    texto: str
    etiqueta: str
    tipo: str           # para el color de la etiqueta (tipo--<tipo>)
    icono: str
    icono_clase: str
    fecha: datetime
    sin_leer: bool
    boton: str
    url_ir: str         # pasa por «ir» para marcarlo leído

    @property
    def origen(self):
        return "pagina" if self.clase == NOVEDAD else "mio"


def _publicos(p):
    publicos = [Novedad.Publico.TODOS]
    if p.tienda is not None:
        publicos.append(Novedad.Publico.TIENDAS)
    if p.es_cliente:
        publicos.append(Novedad.Publico.CLIENTES)
    return publicos


def novedades_para(user, ahora=None):
    """Novedades que le tocan: publicadas, no retiradas, para su tipo de cuenta, de los últimos 6 meses
    y desde que creó su cuenta (las cuentas nuevas no heredan el historial)."""
    ahora = ahora or timezone.now()
    desde = max(user.date_joined, ahora - timedelta(days=DIAS_EN_BANDEJA))
    return Novedad.objects.filter(
        retirada_el__isnull=True, publicada_el__lte=ahora, publicada_el__gte=desde,
        publico__in=_publicos(perfil(user)),
    )


def _lecturas(user, ids):
    return {lec.novedad_id: lec for lec in Lectura.objects.filter(usuario=user, novedad_id__in=ids)}


def items(user, filtro="", limite=None):
    p = perfil(user)
    novedades = list(novedades_para(user))
    lecturas = _lecturas(user, [n.pk for n in novedades])
    lista = []
    if filtro != "mias":
        for n in novedades:
            lec = lecturas.get(n.pk)
            if lec and lec.oculta_el:
                continue
            sin_leer = not (lec and lec.leida_el)
            puede = n.url_destino and destinos.puede_entrar(p, n.destino)
            lista.append(Item(
                NOVEDAD, n.pk, n.titulo, n.texto, n.get_tipo_display(), n.tipo, ICONOS_NOVEDAD.get(n.tipo, "stars"),
                "pagina", n.publicada_el, sin_leer, n.boton if puede else "",
                reverse("novedades:ir", args=[NOVEDAD, n.pk]),
            ))
    if filtro != "pagina":
        for a in AvisoPersonal.objects.filter(usuario=user, oculto_el__isnull=True):
            icono, icono_clase, etiqueta = ICONOS_AVISO.get(a.tipo, ("bell", "pagina", "Aviso"))
            lista.append(Item(
                AVISO, a.pk, a.titulo, a.texto, etiqueta, "aviso", icono, icono_clase, a.creado_el,
                a.leido_el is None, a.texto_boton if a.url_segura else "", reverse("novedades:ir", args=[AVISO, a.pk]),
            ))
    if filtro == "no_leidas":
        lista = [i for i in lista if i.sin_leer]
    lista.sort(key=lambda i: i.fecha, reverse=True)
    return lista[:limite] if limite else lista


def _con_lectura(user, ids, *campos):
    """De esas novedades, las que ya tienen alguno de esos campos puestos en su Lectura."""
    condicion = Q()
    for campo in campos:
        condicion |= Q(**{f"{campo}__isnull": False})
    return set(
        Lectura.objects.filter(condicion, usuario=user, novedad_id__in=ids).values_list("novedad_id", flat=True)
    )


def sin_leer(user):
    ids = set(novedades_para(user).values_list("pk", flat=True))
    novedades = len(ids - _con_lectura(user, ids, "leida_el", "oculta_el"))
    avisos = AvisoPersonal.objects.filter(usuario=user, leido_el__isnull=True, oculto_el__isnull=True).count()
    return novedades + avisos


def _anotar(user, novedad_ids, **campos):
    """Guarda en la Lectura de cada novedad (la crea si no existe) los campos dados, sin pisar los ya puestos."""
    if not novedad_ids:
        return
    existentes = set(Lectura.objects.filter(usuario=user, novedad_id__in=novedad_ids).values_list("novedad_id", flat=True))
    Lectura.objects.bulk_create(
        [Lectura(usuario=user, novedad_id=i, **campos) for i in set(novedad_ids) - existentes],
        ignore_conflicts=True,
    )
    for campo, valor in campos.items():
        Lectura.objects.filter(usuario=user, novedad_id__in=novedad_ids, **{f"{campo}__isnull": True}).update(**{campo: valor})


def marcar_leidas(user):
    ahora = timezone.now()
    _anotar(user, list(novedades_para(user).values_list("pk", flat=True)), leida_el=ahora)
    AvisoPersonal.objects.filter(usuario=user, leido_el__isnull=True).update(leido_el=ahora)


def marcar_una(user, clase, pk):
    """Marca un aviso como leído y devuelve su dirección (o None si no es suyo)."""
    ahora = timezone.now()
    if clase == NOVEDAD:
        novedad = novedades_para(user).filter(pk=pk).first()
        if novedad is None:
            return None
        _anotar(user, [novedad.pk], leida_el=ahora)
        return novedad.url_destino if destinos.puede_entrar(perfil(user), novedad.destino) else ""
    aviso = AvisoPersonal.objects.filter(usuario=user, pk=pk).first()
    if aviso is None:
        return None
    if aviso.leido_el is None:
        aviso.leido_el = ahora
        aviso.save(update_fields=["leido_el"])
    return aviso.url_segura


def quitar(user, elegidos):
    """Quita de la bandeja las novedades y avisos elegidos ({"n": [...], "a": [...]}). Devuelve lo quitado."""
    ahora = timezone.now()
    n_ids = list(novedades_para(user).filter(pk__in=elegidos.get(NOVEDAD, [])).values_list("pk", flat=True))
    _anotar(user, n_ids, oculta_el=ahora)
    a_qs = AvisoPersonal.objects.filter(usuario=user, pk__in=elegidos.get(AVISO, []), oculto_el__isnull=True)
    a_ids = list(a_qs.values_list("pk", flat=True))
    a_qs.update(oculto_el=ahora)
    return {NOVEDAD: n_ids, AVISO: a_ids}


def todo_lo_visible(user):
    return {
        NOVEDAD: [i.pk for i in items(user, "pagina")],
        AVISO: list(AvisoPersonal.objects.filter(usuario=user, oculto_el__isnull=True).values_list("pk", flat=True)),
    }


def restaurar(user, quitados):
    """«Deshacer»: vuelve a poner en la bandeja lo que se quitó."""
    Lectura.objects.filter(usuario=user, novedad_id__in=quitados.get(NOVEDAD, [])).update(oculta_el=None)
    AvisoPersonal.objects.filter(usuario=user, pk__in=quitados.get(AVISO, [])).update(oculto_el=None)


# ---------- Chip «Nuevo» ----------

def novedades_con_chip(ahora=None):
    ahora = ahora or timezone.now()
    return Novedad.objects.filter(
        chip_nuevo=True, retirada_el__isnull=True, publicada_el__lte=ahora,
        publicada_el__gt=ahora - timedelta(days=DIAS_CHIP),
    ).exclude(destino="")


def chips_para(user):
    """Entradas del menú que llevan el chip «Nuevo» para esta persona."""
    p = perfil(user)
    candidatas = [
        n for n in novedades_con_chip().filter(publico__in=_publicos(p), publicada_el__gte=user.date_joined)
        if destinos.puede_entrar(p, n.destino)
    ]
    if not candidatas:
        return set()
    vistas = set(
        Lectura.objects.filter(usuario=user, novedad__in=candidatas, chip_visto_el__isnull=False)
        .values_list("novedad_id", flat=True)
    )
    lugares = set()
    for n in candidatas:
        if n.pk not in vistas:
            lugares |= destinos.lugares_del_chip(n.destino)
    return lugares


def entro_a(user, vista):
    """La persona abrió una página: si era la sección de un chip «Nuevo», el chip se le quita."""
    ids = [n.pk for n in novedades_con_chip() if (d := destinos.obtener(n.destino)) and d.vista == vista]
    _anotar(user, ids, chip_visto_el=timezone.now())


# ---------- Ventanita «¿Qué hay de nuevo?» ----------

def ventanita_para(user):
    """La novedad destacada más reciente que todavía no vio. Se anota como vista al mostrarla (una sola vez)."""
    ahora = timezone.now()
    candidatas = list(
        novedades_para(user, ahora).filter(destacada=True, publicada_el__gt=ahora - timedelta(days=DIAS_VENTANITA))
    )
    if not candidatas:
        return None
    vistas = _con_lectura(user, [n.pk for n in candidatas], "ventanita_vista_el", "oculta_el")
    novedad = next((n for n in candidatas if n.pk not in vistas), None)
    if novedad is not None:
        _anotar(user, [novedad.pk], ventanita_vista_el=ahora)
    return novedad


# ---------- «Deshacer» (se guarda en la sesión unos minutos) ----------

CLAVE_DESHACER = "novedades_quitados"
CLAVE_AVISO_DESHACER = "novedades_mostrar_deshacer"
MINUTOS_DESHACER = 5


def recordar_para_deshacer(request, quitados):
    total = len(quitados[NOVEDAD]) + len(quitados[AVISO])
    if not total:
        return
    request.session[CLAVE_DESHACER] = {**quitados, "cuando": timezone.now().isoformat(), "total": total}
    request.session[CLAVE_AVISO_DESHACER] = True


def para_deshacer(request):
    datos = request.session.get(CLAVE_DESHACER)
    if not datos:
        return None
    try:
        cuando = datetime.fromisoformat(datos["cuando"])
    except (KeyError, ValueError):
        return None
    if timezone.now() - cuando > timedelta(minutes=MINUTOS_DESHACER):
        request.session.pop(CLAVE_DESHACER, None)
        return None
    return datos
