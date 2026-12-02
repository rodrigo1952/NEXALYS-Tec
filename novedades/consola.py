"""Consola del administrador: publicar, editar, retirar y eliminar novedades."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from administracion import acciones
from administracion.models import AccionAdmin
from cuentas.views import rol_requerido

from . import destinos
from .forms import NovedadForm
from .models import Novedad

solo_admin = rol_requerido("Administrador")


def _destinatarios(novedad):
    """Cuántas cuentas pueden ver la novedad (para «Vista por X de Y»)."""
    usuarios = get_user_model().objects.filter(is_active=True, date_joined__lte=novedad.publicada_el)
    if novedad.publico == Novedad.Publico.TIENDAS:
        usuarios = usuarios.filter(tienda__isnull=False)
    elif novedad.publico == Novedad.Publico.CLIENTES:
        usuarios = usuarios.filter(groups__name="Cliente")
    return usuarios.distinct().count()


@solo_admin
def lista(request):
    novedades = list(Novedad.objects.annotate(
        leidas=Count("lecturas", filter=Q(lecturas__leida_el__isnull=False))
    ).select_related("creada_por"))
    for novedad in novedades:
        novedad.destinatarios = _destinatarios(novedad)
        novedad.destino_nombre = destinos.obtener(novedad.destino).nombre if destinos.obtener(novedad.destino) else ""
    return render(request, "novedades/consola_lista.html", {"novedades": novedades})


def _formulario(request, novedad=None):
    form = NovedadForm(request.POST or None, instance=novedad)
    if request.method == "POST" and form.is_valid():
        nueva = novedad is None
        novedad = form.save(commit=False)
        if nueva:
            novedad.creada_por = request.user
            novedad.publicada_el = timezone.now()
        novedad.save()
        messages.success(request, "Novedad publicada: ya aparece en las campanitas." if nueva else "Cambios guardados.")
        return redirect("novedades:consola_lista")
    grupos = [
        (para, titulo, [(clave, d) for clave, d in destinos.DESTINOS.items() if d.para == para])
        for para, titulo in destinos.GRUPOS
    ]
    return render(request, "novedades/consola_form.html", {
        "form": form, "novedad": novedad, "grupos_destino": grupos,
        "botones_por_defecto": {clave: destinos.texto_boton(clave) for clave in destinos.DESTINOS},
    })


@solo_admin
def crear(request):
    return _formulario(request)


@solo_admin
def editar(request, pk):
    return _formulario(request, get_object_or_404(Novedad, pk=pk))


@solo_admin
@require_POST
def retirar(request, pk):
    """«Retirar» la quita de todas las bandejas sin borrarla (se puede volver a publicar)."""
    novedad = get_object_or_404(Novedad, pk=pk)
    if novedad.retirada:
        novedad.retirada_el = None
        messages.success(request, f"«{novedad.titulo}» volvió a publicarse.")
    else:
        novedad.retirada_el = timezone.now()
        messages.success(request, f"«{novedad.titulo}» se retiró de todas las bandejas.")
    novedad.save(update_fields=["retirada_el"])
    return redirect("novedades:consola_lista")


@solo_admin
def eliminar(request, pk):
    """«Eliminar definitivamente»: borra la novedad y sus lecturas. Queda anotado en el Historial."""
    novedad = get_object_or_404(Novedad, pk=pk)
    if request.method == "POST":
        titulo = novedad.titulo
        lecturas = novedad.lecturas.count()
        novedad.delete()
        acciones.registrar(request.user, AccionAdmin.Tipo.ELIMINAR_NOVEDAD, f"Novedad «{titulo}»",
                           f"Se borraron también sus {lecturas} lectura(s).")
        messages.success(request, f"«{titulo}» se eliminó definitivamente.")
        return redirect("novedades:consola_lista")
    return render(request, "novedades/consola_eliminar.html", {"novedad": novedad})
