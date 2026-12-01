"""Bandeja de Novedades: la página «Novedades» y las acciones de la campanita."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import bandeja

FILTROS = {"": "Todas", "no_leidas": "No leídas", "pagina": "De la página", "mias": "Para mí"}


def _volver(request):
    """Regresa a la página desde donde se tocó el botón (solo direcciones de este sitio)."""
    siguiente = request.POST.get("siguiente") or request.GET.get("siguiente") or ""
    if siguiente and url_has_allowed_host_and_scheme(siguiente, allowed_hosts={request.get_host()},
                                                     require_https=request.is_secure()):
        return redirect(siguiente)
    return redirect("novedades:lista")


def _es_ajax(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


@login_required
def lista(request):
    filtro = request.GET.get("ver", "")
    if filtro not in FILTROS:
        filtro = ""
    elementos = bandeja.items(request.user, filtro)
    respuesta = render(request, "novedades/lista.html", {
        "elementos": elementos, "filtro": filtro, "filtros": FILTROS,
        "bandeja_vacia": not elementos and not bandeja.items(request.user, limite=1),
    })
    # Se marcan como leídas DESPUÉS de mostrarlas: así se ve cuáles eran nuevas.
    bandeja.marcar_leidas(request.user)
    return respuesta


@login_required
@require_POST
def marcar_leidas(request):
    bandeja.marcar_leidas(request.user)
    if _es_ajax(request):
        return JsonResponse({"ok": True})
    return _volver(request)


@login_required
def ir(request, clase, pk):
    """Botón de un aviso («Ver cómo funciona →»): lo marca leído y lleva a su sección."""
    if clase not in (bandeja.NOVEDAD, bandeja.AVISO):
        raise Http404
    destino = bandeja.marcar_una(request.user, clase, pk)
    if destino is None:
        raise Http404
    return redirect(destino or "novedades:lista")


@login_required
@require_POST
def quitar(request, clase, pk):
    if clase not in (bandeja.NOVEDAD, bandeja.AVISO):
        raise Http404
    quitados = bandeja.quitar(request.user, {clase: [pk]})
    bandeja.recordar_para_deshacer(request, quitados)
    return _volver(request)


@login_required
@require_POST
def vaciar(request):
    quitados = bandeja.quitar(request.user, bandeja.todo_lo_visible(request.user))
    bandeja.recordar_para_deshacer(request, quitados)
    return _volver(request)


@login_required
@require_POST
def deshacer(request):
    datos = bandeja.para_deshacer(request)
    if datos is None:
        messages.info(request, "Ya pasó el tiempo para deshacer.")
    else:
        bandeja.restaurar(request.user, datos)
        request.session.pop(bandeja.CLAVE_DESHACER, None)
        messages.success(request, "Listo, volvió a tu bandeja." if datos["total"] == 1 else "Listo, volvieron a tu bandeja.")
    return _volver(request)
