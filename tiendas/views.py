import logging
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from catalogo.models import Producto
from cuentas import codigos, limites
from cuentas.models import ConsentimientoPrivacidad
from cuentas.privacidad import registrar_aceptacion
from cuentas.concurrencia import validar_y_guardar
from cuentas.reautenticacion import confirmada_recientemente, marcar_confirmada

from .decorators import tienda_requerida
from .etiquetas import especialidades_por_tienda, etiquetas
from .forms import HORAS_SUGERIDAS, EditarTiendaForm, LogoForm, RegistroTiendaForm, horario_formset
from .models import CENTRO_QUILLABAMBA, Tienda
from .reloj import reloj_del_dia
from .verificacion import enviar_bienvenida, enviar_correo_verificacion, horas_validez, leer_token

logger = logging.getLogger(__name__)


def con_mapa(vista):
    """
    Páginas con mapa de OpenStreetMap: sus servidores de mapas piden saber desde qué sitio se
    piden los cuadritos del mapa (cabecera Referer). Django, por seguridad, no la envía a otros
    sitios («same-origin»); en estas páginas se envía solo el dominio (nunca la ruta ni datos).
    """
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        respuesta = vista(request, *args, **kwargs)
        respuesta["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return respuesta
    return envoltura


def _enviar_verificacion(request, tienda):
    """Envía el correo y avisa al usuario si falló (flujo alternativo del CU-01)."""
    try:
        enviar_correo_verificacion(request, tienda)
    except Exception:  # p. ej. el servidor de correo no responde
        logger.exception("No se pudo enviar el correo de verificación")
        messages.warning(
            request,
            "No pudimos enviar el correo de verificación. Inténtalo de nuevo desde tu panel.",
        )
        return False
    return True


def registro_tienda(request):
    """CU-01 Registrar tienda."""
    if request.user.is_authenticated:
        messages.info(request, "Cierra sesión para registrar una nueva tienda.")
        return redirect("inicio")

    if request.method == "POST":
        form = RegistroTiendaForm(request.POST)
        usuario = validar_y_guardar(form)  # usuario y tienda se guardan juntos o no se guarda nada
        if usuario:
            login(request, usuario)
            # Prueba del consentimiento (Ley 29733): versión de la política, fecha y conexión.
            registrar_aceptacion(request, usuario, ConsentimientoPrivacidad.Origen.REGISTRO_TIENDA)
            if _enviar_verificacion(request, usuario.tienda):
                messages.success(
                    request,
                    f"¡Tienda registrada! Te enviamos un correo a {usuario.email} con un botón y un código "
                    "para verificar tu correo y activar tu tienda.",
                )
            return redirect("tiendas:panel")
    else:
        form = RegistroTiendaForm()

    return render(request, "tiendas/registro_tienda.html", {"form": form})


def verificar(request, token):
    """Activa la tienda cuando el propietario abre el enlace del correo."""
    tienda_id = leer_token(token)
    tienda = Tienda.objects.filter(pk=tienda_id).first() if tienda_id else None
    if tienda is None:
        return render(request, "tiendas/verificacion_invalida.html", status=400)

    if tienda.estado == Tienda.Estado.SUSPENDIDA:
        messages.error(request, "Tu tienda está suspendida. Comunícate con el administrador.")
    elif tienda.marcar_verificada():
        codigos.borrar(tienda.usuario)
        enviar_bienvenida(request, tienda)
        messages.success(request, "¡Correo verificado! Tu tienda ya está activa y puede publicar productos.")
    else:
        messages.info(request, "Tu correo ya había sido verificado.")

    if request.user.is_authenticated and request.user.pk == tienda.usuario_id:
        return redirect("tiendas:panel")
    return redirect("login")


@require_POST
@tienda_requerida(activa=False)
def verificar_codigo(request):
    """
    Otra forma de verificar: escribir en el panel el código de 6 dígitos del correo.
    Límite: 5 códigos equivocados cada 15 minutos por tienda.
    """
    tienda = request.tienda
    if tienda.estado != Tienda.Estado.PENDIENTE:
        messages.info(request, "Tu tienda no necesita verificación.")
        return redirect("tiendas:panel")
    clave = f"tienda-{tienda.pk}"
    espera = limites.segundos_de_espera(limites.CODIGO, request, clave)
    if espera:
        messages.error(request, limites.mensaje_de_espera(espera))
        return redirect("tiendas:panel")
    if not codigos.es_valido(tienda.usuario, request.POST.get("codigo"), horas_validez()):
        limites.anotar(limites.CODIGO, request, clave)
        messages.error(request, "El código no es correcto o ya venció. Revisa el último correo o pide uno nuevo.")
        return redirect("tiendas:panel")
    if tienda.marcar_verificada():
        codigos.borrar(tienda.usuario)
        enviar_bienvenida(request, tienda)
        messages.success(request, "¡Correo verificado! Tu tienda ya está activa y puede publicar productos.")
    return redirect("tiendas:panel")


@require_POST
@tienda_requerida(activa=False)
def reenviar_verificacion(request):
    tienda = request.tienda
    if tienda.estado != Tienda.Estado.PENDIENTE:
        messages.info(request, "Tu tienda no necesita verificación.")
        return redirect("tiendas:panel")
    # Límite: 3 enlaces por hora (cuentas/limites.py).
    clave = f"tienda-{tienda.pk}"
    espera = limites.segundos_de_espera(limites.CORREO_TIENDA, request, clave)
    if espera:
        messages.error(request, limites.mensaje_de_espera(espera))
        return redirect("tiendas:panel")
    limites.anotar(limites.CORREO_TIENDA, request, clave)
    if _enviar_verificacion(request, tienda):
        messages.success(request, f"Te enviamos un correo nuevo a {request.user.email} (el código anterior ya no sirve).")
    return redirect("tiendas:panel")


@tienda_requerida(activa=False)
def panel(request):
    tienda = request.tienda
    productos = Producto.objects.filter(tienda=tienda)
    contexto = {
        "tienda": tienda,
        "total_productos": productos.count(),
        "publicados": productos.filter(activo=True).count(),
        "agotados": productos.filter(stock=0, activo=True, oculto_por_admin=False).count(),  # los que el cliente ve
        # Privacidad: solo cantidades, nunca quiénes guardaron cada producto.
        "mas_guardados": (
            productos.annotate(num_favoritos=Count("favoritos"))
            .filter(num_favoritos__gt=0)
            .order_by("-num_favoritos", "nombre")[:5]
        ),
    }
    contexto["etiquetas"] = etiquetas(tienda, especialidades_por_tienda([tienda.pk]).get(tienda.pk, []))
    return render(request, "tiendas/panel.html", contexto)


@con_mapa
@tienda_requerida(activa=False)
def editar(request):
    """La tienda edita sus datos, su logo y su horario de atención."""
    tienda = request.tienda
    form = EditarTiendaForm(
        request.POST or None, request.FILES or None, instance=tienda, prefix="datos",
        usuario=request.user, ya_confirmada=confirmada_recientemente(request),
    )
    # Si el formulario llega sin la parte del horario (p. ej. desde otra página), el horario no se toca.
    con_horario = request.method != "POST" or "horario-TOTAL_FORMS" in request.POST
    horario = horario_formset(request.POST if request.method == "POST" and con_horario else None, tienda)
    if request.method == "POST":
        datos_validos = form.is_valid()  # se validan los dos para mostrar todos los errores
        horario_valido = horario.is_valid() if con_horario else True
        if datos_validos and horario_valido:
            try:
                with transaction.atomic():  # datos y horario se guardan juntos o nada
                    form.save()
                    if con_horario:
                        horario.save(tienda)
            except IntegrityError:
                # Concurrencia: otra tienda tomó el mismo nombre o WhatsApp en este instante.
                form.add_error(None, "Otra tienda acaba de registrar ese nombre o WhatsApp. Revisa los datos.")
            else:
                if form.clave_confirmada:
                    marcar_confirmada(request)
                messages.success(request, "Los datos de tu tienda se actualizaron correctamente.")
                return redirect("tiendas:panel")
    return render(request, "tiendas/editar.html", {
        "form": form, "horario": horario, "tienda": tienda, "horas_sugeridas": HORAS_SUGERIDAS,
        # Las especialidades salen solas de sus productos: se le muestran para que sepa cuáles son.
        "especialidades": especialidades_por_tienda([tienda.pk]).get(tienda.pk, []),
        "centro_mapa": [str(c) for c in CENTRO_QUILLABAMBA],  # texto con punto (sin formato local)
    })


@require_POST
@tienda_requerida(activa=False)
def cambiar_logo(request):
    """Cambia o quita el logo desde el círculo del menú de la cuenta (ventana con vista previa)."""
    tienda = request.tienda
    destino = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = reverse("tiendas:panel")
    if request.POST.get("quitar"):
        if tienda.logo:
            tienda.logo = None
            tienda.save()
            messages.success(request, "Quitaste el logo de tu tienda.")
        return redirect(destino)
    form = LogoForm(request.POST, request.FILES, instance=tienda)
    if form.is_valid() and form.cleaned_data.get("logo"):
        form.save()
        messages.success(request, "¡Listo! Tu tienda ya tiene el logo nuevo.")
    else:
        errores = [e for lista in form.errors.values() for e in lista] or ["Elige una imagen."]
        messages.error(request, "No se pudo cambiar el logo: " + " ".join(errores))
    return redirect(destino)


@con_mapa
def perfil(request, pk):
    """CU-06 Consultar ubicación de tienda: perfil público con dirección y productos."""
    if request.GET.get("desde") == "qr":
        # Llegó escaneando el QR de la tienda: se cuenta (tiendas/qr.py) y se deja la dirección limpia,
        # para que al recargar o compartir el enlace no se cuente otra vez.
        from . import qr

        tienda = get_object_or_404(Tienda, pk=pk, estado=Tienda.Estado.ACTIVA)
        qr.registrar_escaneo(request, tienda)
        return redirect(tienda)
    tienda = get_object_or_404(
        Tienda.objects.prefetch_related("horarios"), pk=pk, estado=Tienda.Estado.ACTIVA
    )
    productos = (
        Producto.objects.visibles()
        .filter(tienda=tienda)
        .select_related("categoria", "marca", "tienda")
        .order_by(Lower("nombre"), "pk")  # A → Z
    )
    especialidades = especialidades_por_tienda([tienda.pk]).get(tienda.pk, [])
    return render(request, "tiendas/perfil.html", {
        "tienda": tienda,
        "productos": productos,
        "etiquetas": etiquetas(tienda, especialidades),  # lema, servicios y especialidades (tiendas/etiquetas.py)
        "reloj": reloj_del_dia(tienda),  # reloj del horario del local (tiendas/reloj.py)
    })


@require_GET
@never_cache
def horario_reloj(request, pk):
    """Solo el reloj del horario (dic 2026): static/js/reloj_horario.js lo pide cada minuto."""
    tienda = get_object_or_404(Tienda.objects.prefetch_related("horarios"), pk=pk, estado=Tienda.Estado.ACTIVA)
    return render(request, "tiendas/_reloj_horario.html", {"tienda": tienda, "reloj": reloj_del_dia(tienda)})


@con_mapa
def cercanas(request):
    """
    Tiendas cercanas (para todos, también visitantes): mapa con las tiendas activas y una lista
    que, si la persona comparte su ubicación, se ordena de la más cercana a la más lejana.
    La ubicación del cliente se usa SOLO en su navegador: nunca llega al servidor ni se guarda.
    """
    visibles = Q(productos__activo=True, productos__oculto_por_admin=False)
    tiendas = (
        Tienda.objects.filter(estado=Tienda.Estado.ACTIVA)
        .prefetch_related("horarios")
        .annotate(num_productos=Count("productos", filter=visibles))
        .order_by(Lower("nombre"))
    )
    tiendas = list(tiendas)
    especialidades = especialidades_por_tienda(t.pk for t in tiendas)

    # Filtro por servicio (?servicio=repara_celulares) o por especialidad (?especialidad=<id de categoría>).
    servicios_lista = [{"campo": c, "texto": t, "icono": i} for c, t, i in Tienda.SERVICIOS]
    campos_servicio = {s["campo"] for s in servicios_lista}
    servicio = request.GET.get("servicio", "")
    servicio = servicio if servicio in campos_servicio else ""
    try:
        especialidad = int(request.GET.get("especialidad", ""))
    except ValueError:
        especialidad = None
    opciones_especialidad = {}
    for lista_esp in especialidades.values():
        for e in lista_esp:
            opciones_especialidad[e["id"]] = e["texto"]
    if especialidad not in opciones_especialidad:
        especialidad = None
    filtros = {
        "servicios": [s for s in servicios_lista if any(getattr(t, s["campo"]) for t in tiendas)],
        "especialidades": sorted(({"id": i, "texto": n} for i, n in opciones_especialidad.items()),
                                 key=lambda e: e["texto"].lower()),
        "servicio": servicio,
        "especialidad": especialidad,
        "total": len(tiendas),
    }
    if servicio:
        tiendas = [t for t in tiendas if getattr(t, servicio)]
    if especialidad:
        tiendas = [t for t in tiendas if any(e["id"] == especialidad for e in especialidades.get(t.pk, []))]

    lista = []
    for tienda in tiendas:
        estado = tienda.estado_atencion()
        lista.append({
            "id": tienda.pk,
            "nombre": tienda.nombre,
            "inicial": tienda.nombre[:1].upper(),
            "logo": tienda.logo.url if tienda.logo else "",
            "direccion": tienda.direccion,
            "lat": float(tienda.latitud) if tienda.tiene_ubicacion else None,
            "lng": float(tienda.longitud) if tienda.tiene_ubicacion else None,
            "perfil": reverse("tiendas:perfil", args=[tienda.pk]),
            "whatsapp": tienda.enlace_whatsapp_consulta(request.user),
            "como_llegar": tienda.enlace_como_llegar(),
            "abierto": estado["abierto"] if estado else None,
            "estado": estado["texto"] if estado else "",
            "productos": tienda.num_productos,
            "etiquetas": etiquetas(tienda, especialidades.get(tienda.pk, [])),
        })
    lista.sort(key=lambda t: t["lat"] is None)  # primero las que marcaron su local (A → Z), luego las demás
    return render(request, "tiendas/cercanas.html", {
        "tiendas": lista,
        "filtros": filtros,
        "con_ubicacion": sum(1 for t in lista if t["lat"] is not None),
        "centro_mapa": [str(c) for c in CENTRO_QUILLABAMBA],  # texto con punto (sin formato local)
    })


# ---------------------------------------------------------------------------
# Código QR de la tienda (cartel para imprimir y descargas)
# ---------------------------------------------------------------------------

@tienda_requerida()
def qr_cartel(request):
    """«Mi código QR»: escaneos, cartel con logo, nombre y QR para pegar en el local, compartir y descargas."""
    from django.conf import settings
    from django.utils.safestring import mark_safe

    from . import qr

    tienda = request.tienda
    return render(request, "tiendas/qr_cartel.html", {
        "tienda": tienda,
        "qr_svg": mark_safe(qr.svg(tienda)),  # lo genera segno: solo dibujos, sin texto del usuario
        "enlace": tienda.enlace_publico(),  # el que se ve y se comparte: sin «?desde=qr»
        "escaneos": qr.resumen_escaneos(tienda),
        "es_local": "127.0.0.1" in settings.SITIO_URL or "localhost" in settings.SITIO_URL,
    })


@tienda_requerida()
def qr_descargar(request, formato):
    from django.http import Http404, HttpResponse
    from django.utils.text import slugify

    from . import qr

    if formato not in ("png", "svg"):
        raise Http404
    respuesta = HttpResponse(qr.archivo(request.tienda, formato), content_type="image/png" if formato == "png" else "image/svg+xml")
    respuesta["Content-Disposition"] = f'attachment; filename="qr-{slugify(request.tienda.nombre) or "tienda"}.{formato}"'
    return respuesta

