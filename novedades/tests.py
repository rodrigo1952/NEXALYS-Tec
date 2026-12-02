"""
Bandeja de Novedades (dic 2026): campanita, avisos personales, chip «Nuevo», ventanita y consola.
Ejecutar con:  python manage.py test novedades
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from administracion.models import AccionAdmin
from catalogo.models import Categoria, Marca, Producto
from favoritos.models import Favorito
from tiendas.models import Tienda
from tiendas.tests import crear_tienda

from . import bandeja, limpieza
from .models import AvisoPersonal, Lectura, Novedad

CLAVE = "ClaveSegura#2026"


def crear_cliente(usuario="cliente1"):
    user = User.objects.create_user(usuario, f"{usuario}@ejemplo.com", CLAVE)
    user.groups.add(Group.objects.get(name="Cliente"))
    return user


def crear_admin(usuario="jefe"):
    user = User.objects.create_user(usuario, f"{usuario}@ejemplo.com", CLAVE)
    user.groups.add(Group.objects.get(name="Administrador"))
    return user


def publicar(**datos):
    valores = {"titulo": "Algo nuevo", "texto": "Una explicación corta.", "publicada_el": timezone.now()}
    valores.update(datos)
    return Novedad.objects.create(**valores)


class BaseNovedades(TestCase):
    def setUp(self):
        self.tienda = crear_tienda()
        self.cliente = crear_cliente()
        self.admin = crear_admin()


class QuienVeQueTests(BaseNovedades):
    def test_cada_publico_ve_lo_suyo(self):
        todos = publicar(titulo="Para todos")
        tiendas = publicar(titulo="Para tiendas", publico=Novedad.Publico.TIENDAS)
        clientes = publicar(titulo="Para clientes", publico=Novedad.Publico.CLIENTES)
        self.assertEqual(set(bandeja.novedades_para(self.tienda.usuario)), {todos, tiendas})
        self.assertEqual(set(bandeja.novedades_para(self.cliente)), {todos, clientes})
        self.assertEqual(set(bandeja.novedades_para(self.admin)), {todos})

    def test_cuentas_nuevas_no_heredan_el_historial(self):
        vieja = publicar(titulo="Antes de registrarse", publicada_el=timezone.now() - timedelta(days=3))
        User.objects.filter(pk=self.cliente.pk).update(date_joined=timezone.now() - timedelta(days=1))
        self.cliente.refresh_from_db()
        self.assertNotIn(vieja, bandeja.novedades_para(self.cliente))

    def test_retiradas_y_de_mas_de_6_meses_no_salen(self):
        for user in (self.cliente,):
            User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=400))
        self.cliente.refresh_from_db()
        publicar(titulo="Retirada", retirada_el=timezone.now())
        publicar(titulo="Muy vieja", publicada_el=timezone.now() - timedelta(days=200))
        vigente = publicar(titulo="Vigente", publicada_el=timezone.now() - timedelta(days=100))
        self.assertEqual(list(bandeja.novedades_para(self.cliente)), [vigente])


class CampanitaTests(BaseNovedades):
    def test_numero_rojo_y_lista_en_la_cabecera(self):
        publicar(titulo="Quita todas tus ofertas vencidas de una vez", publico=Novedad.Publico.TIENDAS,
                 tipo=Novedad.Tipo.NUEVO, destino="ofertas_vencidas", texto_boton="Ver cómo funciona")
        self.client.force_login(self.tienda.usuario)
        html = self.client.get(reverse("catalogo:mis_productos")).content.decode()
        self.assertIn("data-campanita", html)
        self.assertIn('data-contador-novedades>1</span>', html)
        self.assertIn("Quita todas tus ofertas vencidas de una vez", html)
        self.assertIn("Ver cómo funciona", html)
        self.assertIn('class="tipo tipo--nuevo">Nuevo</span>', html)
        self.assertIn("data-punto-novedades", html)  # punto rojo en el ☰ del celular
        self.assertIn("js/novedades.js", html)

    def test_visitante_no_tiene_campanita(self):
        publicar()
        html = self.client.get(reverse("inicio")).content.decode()
        self.assertNotIn("data-campanita", html)
        self.assertNotIn("js/novedades.js", html)

    def test_el_boton_solo_lo_ve_quien_puede_entrar(self):
        publicar(titulo="Cartel QR mejorado", destino="qr")  # para todos, pero «Mi código QR» es de tiendas
        self.assertEqual(bandeja.items(self.cliente)[0].boton, "")
        self.assertEqual(bandeja.items(self.tienda.usuario)[0].boton, "Ir a Mi código QR")
        Tienda.objects.filter(pk=self.tienda.pk).update(estado=Tienda.Estado.SUSPENDIDA)
        usuario = User.objects.get(pk=self.tienda.usuario.pk)
        self.assertEqual(bandeja.items(usuario)[0].boton, "")

    def test_abrir_la_campanita_marca_leidas(self):
        publicar()
        AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="x", clave="x")
        self.client.force_login(self.cliente)
        self.assertEqual(bandeja.sin_leer(self.cliente), 2)
        respuesta = self.client.post(reverse("novedades:marcar_leidas"), HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(respuesta.json(), {"ok": True})
        self.assertEqual(bandeja.sin_leer(self.cliente), 0)

    def test_boton_ir_marca_leida_y_lleva_a_la_seccion(self):
        novedad = publicar(destino="ofertas_vencidas", publico=Novedad.Publico.TIENDAS)
        self.client.force_login(self.tienda.usuario)
        respuesta = self.client.get(reverse("novedades:ir", args=["n", novedad.pk]))
        self.assertRedirects(respuesta, reverse("catalogo:mis_productos") + "?ver=oferta_vencida", fetch_redirect_response=False)
        self.assertTrue(Lectura.objects.get(novedad=novedad).leida_el)

    def test_no_se_puede_ir_al_aviso_de_otro(self):
        aviso = AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="x", clave="x", url="/")
        self.client.force_login(self.tienda.usuario)
        self.assertEqual(self.client.get(reverse("novedades:ir", args=["a", aviso.pk])).status_code, 404)

    def test_aviso_con_url_externa_no_tiene_boton(self):
        AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="x", clave="x",
                                     url="https://otro-sitio.com", texto_boton="Ver")
        self.assertEqual(bandeja.items(self.cliente)[0].boton, "")


class PaginaNovedadesTests(BaseNovedades):
    def test_pagina_muestra_y_luego_marca_leidas(self):
        publicar(titulo="Primera novedad")
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("novedades:lista"))
        self.assertContains(respuesta, "Primera novedad")
        self.assertContains(respuesta, 'class="aviso sin-leer"')
        self.assertEqual(bandeja.sin_leer(self.cliente), 0)
        self.assertContains(self.client.get(reverse("novedades:lista")), 'class="aviso leido"')

    def test_filtros(self):
        publicar(titulo="De la página")
        AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="Mío", clave="m")
        self.client.force_login(self.cliente)
        pagina = self.client.get(reverse("novedades:lista"), {"ver": "pagina"})
        self.assertEqual([i.titulo for i in pagina.context["elementos"]], ["De la página"])
        mias = self.client.get(reverse("novedades:lista"), {"ver": "mias"})
        self.assertEqual([i.titulo for i in mias.context["elementos"]], ["Mío"])

    def test_vacia(self):
        self.client.force_login(self.cliente)
        self.assertContains(self.client.get(reverse("novedades:lista")), "Tu bandeja está vacía")

    def test_requiere_iniciar_sesion(self):
        self.assertEqual(self.client.get(reverse("novedades:lista")).status_code, 302)


class QuitarVaciarDeshacerTests(BaseNovedades):
    def setUp(self):
        super().setUp()
        self.novedad = publicar(titulo="Para todos")
        self.aviso = AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="Mío", clave="m")
        self.client.force_login(self.cliente)

    def test_quitar_una_novedad_no_la_borra_para_los_demas(self):
        self.client.post(reverse("novedades:quitar", args=["n", self.novedad.pk]))
        self.assertTrue(Novedad.objects.filter(pk=self.novedad.pk).exists())
        self.assertTrue(Lectura.objects.get(usuario=self.cliente).oculta_el)
        self.assertNotIn("Para todos", [i.titulo for i in bandeja.items(self.cliente)])
        self.assertIn("Para todos", [i.titulo for i in bandeja.items(self.tienda.usuario)])

    def test_vaciar_y_deshacer(self):
        respuesta = self.client.post(reverse("novedades:vaciar"), follow=True)
        self.assertEqual(bandeja.items(self.cliente), [])
        self.assertContains(respuesta, "Se quitaron 2 avisos de tu bandeja.")
        self.assertContains(respuesta, reverse("novedades:deshacer"))
        self.client.post(reverse("novedades:deshacer"))
        self.assertEqual(len(bandeja.items(self.cliente)), 2)

    def test_deshacer_vence_a_los_5_minutos(self):
        self.client.post(reverse("novedades:quitar", args=["a", self.aviso.pk]))
        sesion = self.client.session
        datos = sesion[bandeja.CLAVE_DESHACER]
        datos["cuando"] = (timezone.now() - timedelta(minutes=6)).isoformat()
        sesion[bandeja.CLAVE_DESHACER] = datos
        sesion.save()
        self.client.post(reverse("novedades:deshacer"))
        self.assertTrue(AvisoPersonal.objects.get(pk=self.aviso.pk).oculto_el)

    def test_avisos_quitados_se_borran_de_verdad_con_la_limpieza(self):
        self.client.post(reverse("novedades:quitar", args=["a", self.aviso.pk]))
        limpieza.limpiar(timezone.now() + timedelta(hours=2))
        self.assertFalse(AvisoPersonal.objects.filter(pk=self.aviso.pk).exists())

    def test_limpieza_borra_avisos_leidos_de_mas_de_90_dias(self):
        AvisoPersonal.objects.filter(pk=self.aviso.pk).update(
            leido_el=timezone.now(), creado_el=timezone.now() - timedelta(days=91))
        nuevo = AvisoPersonal.objects.create(usuario=self.cliente, tipo=AvisoPersonal.Tipo.FAVORITO, titulo="n", clave="n",
                                             leido_el=timezone.now())
        limpieza.limpiar()
        self.assertFalse(AvisoPersonal.objects.filter(pk=self.aviso.pk).exists())
        self.assertTrue(AvisoPersonal.objects.filter(pk=nuevo.pk).exists())

    def test_eliminar_la_cuenta_borra_sus_avisos_y_lecturas(self):
        bandeja.marcar_leidas(self.cliente)
        self.cliente.delete()
        self.assertFalse(AvisoPersonal.objects.exists())
        self.assertFalse(Lectura.objects.exists())
        self.assertTrue(Novedad.objects.filter(pk=self.novedad.pk).exists())


class ChipNuevoTests(BaseNovedades):
    def test_chip_en_el_menu_hasta_que_entra(self):
        publicar(titulo="Nuevo cartel QR", publico=Novedad.Publico.TIENDAS, destino="qr", chip_nuevo=True)
        self.client.force_login(self.tienda.usuario)
        html = self.client.get(reverse("inicio")).content.decode()
        self.assertIn('Mi código QR<span class="chip-nuevo"', html)
        self.client.get(reverse("tiendas:qr"))
        self.assertNotIn('Mi código QR<span class="chip-nuevo"', self.client.get(reverse("inicio")).content.decode())

    def test_chip_de_una_pestana_tambien_marca_mis_productos(self):
        publicar(publico=Novedad.Publico.TIENDAS, destino="ventas", chip_nuevo=True)
        self.assertEqual(bandeja.chips_para(self.tienda.usuario), {"ventas", "mis_productos"})

    def test_nada_existente_lleva_chip_por_defecto(self):
        self.client.force_login(self.tienda.usuario)
        self.assertNotIn('class="chip-nuevo"', self.client.get(reverse("inicio")).content.decode())

    def test_el_chip_vence_a_los_14_dias(self):
        publicar(publico=Novedad.Publico.TIENDAS, destino="qr", chip_nuevo=True,
                 publicada_el=timezone.now() - timedelta(days=15))
        User.objects.filter(pk=self.tienda.usuario.pk).update(date_joined=timezone.now() - timedelta(days=30))
        self.assertEqual(bandeja.chips_para(User.objects.get(pk=self.tienda.usuario.pk)), set())

    def test_clientes_no_ven_chip_de_tiendas(self):
        publicar(destino="qr", chip_nuevo=True)
        self.assertEqual(bandeja.chips_para(self.cliente), set())


class VentanitaTests(BaseNovedades):
    def test_sale_una_sola_vez(self):
        publicar(titulo="Ahora tienes una bandeja de Novedades", destacada=True)
        self.client.force_login(self.cliente)
        primera = self.client.get(reverse("inicio"))
        self.assertContains(primera, 'id="modal-novedad"')
        self.assertContains(primera, "Ahora tienes una bandeja de Novedades")
        self.assertNotContains(self.client.get(reverse("inicio")), 'id="modal-novedad"')

    def test_no_sale_si_no_es_destacada(self):
        publicar()
        self.client.force_login(self.cliente)
        self.assertNotContains(self.client.get(reverse("inicio")), 'id="modal-novedad"')


class AvisosAutomaticosTests(BaseNovedades):
    def setUp(self):
        super().setUp()
        self.categoria, _ = Categoria.objects.get_or_create(nombre="Celulares")
        self.marca, _ = Marca.objects.get_or_create(nombre="Samsung")

    def producto(self, **datos):
        valores = {"tienda": self.tienda, "categoria": self.categoria, "marca": self.marca, "nombre": "Galaxy A15",
                   "precio": Decimal("699.90"), "stock": 5}
        valores.update(datos)
        return Producto.objects.create(**valores)

    def test_favorito_que_bajo_de_precio(self):
        producto = self.producto()
        Favorito.guardar(self.cliente, producto)
        Producto.objects.filter(pk=producto.pk).update(precio=Decimal("649.90"))
        self.client.force_login(self.cliente)
        self.client.get(reverse("inicio"))
        aviso = AvisoPersonal.objects.get(usuario=self.cliente)
        self.assertEqual(aviso.titulo, "«Galaxy A15» bajó de precio")
        self.assertEqual(aviso.texto, "Ahora cuesta S/ 649.90 (antes S/ 699.90).")
        self.assertEqual(aviso.url, reverse("catalogo:detalle", args=[producto.pk]))
        # No se repite en la siguiente revisión.
        sesion = self.client.session
        sesion.pop("novedades_revisado")
        sesion.save()
        self.client.get(reverse("inicio"))
        self.assertEqual(AvisoPersonal.objects.filter(usuario=self.cliente).count(), 1)

    def test_ofertas_vencidas_un_aviso_por_dia(self):
        hoy = timezone.localdate()
        self.producto(nombre="Cable USB C 60W", precio=Decimal("40"), precio_oferta=Decimal("30"), oferta_hasta=hoy - timedelta(days=1))
        self.producto(nombre="Mouse", precio=Decimal("40"), precio_oferta=Decimal("30"), oferta_hasta=hoy - timedelta(days=2))
        self.client.force_login(self.tienda.usuario)
        self.client.get(reverse("inicio"))
        aviso = AvisoPersonal.objects.get(usuario=self.tienda.usuario)
        self.assertEqual(aviso.titulo, "2 ofertas vencidas")
        self.assertEqual(aviso.texto, "Tus clientes ya ven el precio normal en «Cable USB C 60W» y 1 producto más.")
        self.assertEqual(aviso.url, reverse("catalogo:mis_productos") + "?ver=oferta_vencida")
        # Vence otra el mismo día: no se repite hoy.
        self.producto(nombre="Teclado", precio=Decimal("40"), precio_oferta=Decimal("30"), oferta_hasta=hoy - timedelta(days=1, hours=0))
        Producto.objects.filter(nombre="Teclado").update(oferta_hasta=hoy - timedelta(days=1))
        from . import avisos
        avisos.ofertas_vencidas(self.tienda.usuario, self.tienda)
        self.assertEqual(AvisoPersonal.objects.filter(usuario=self.tienda.usuario).count(), 1)

    def test_reclamo_nuevo_avisa_a_la_tienda(self):
        from reclamos.tests import datos

        self.client.post(reverse("reclamos:libro"), datos(dirigido_a=str(self.tienda.pk)))
        aviso = AvisoPersonal.objects.get(usuario=self.tienda.usuario, tipo=AvisoPersonal.Tipo.RECLAMO)
        self.assertTrue(aviso.titulo.startswith("Nueva hoja de reclamación N.° "))
        self.assertEqual(aviso.texto_boton, "Ver reclamo")


class ConsolaTests(BaseNovedades):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def datos(self, **cambios):
        base = {"titulo": "Quita todas tus ofertas vencidas", "texto": "Hay un botón nuevo.", "publico": "tiendas",
                "tipo": "nuevo", "destino": "ofertas_vencidas", "texto_boton": "", "chip_nuevo": "", "destacada": ""}
        base.update(cambios)
        return base

    def test_solo_administrador(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("novedades:consola_lista")).status_code, 403)

    def test_publicar(self):
        respuesta = self.client.post(reverse("novedades:consola_crear"), self.datos())
        self.assertRedirects(respuesta, reverse("novedades:consola_lista"))
        novedad = Novedad.objects.get()
        self.assertEqual((novedad.creada_por, novedad.boton), (self.admin, "Ir a Oferta vencida"))
        self.assertContains(self.client.get(reverse("novedades:consola_lista")), "0 de 1")

    def test_formulario_con_vista_previa_y_lista_de_secciones(self):
        respuesta = self.client.get(reverse("novedades:consola_crear"))
        self.assertContains(respuesta, "data-vista-novedad")
        self.assertContains(respuesta, '<optgroup label="Para tiendas" data-para="tiendas">')
        self.assertContains(respuesta, "js/novedad_form.js")
        self.assertContains(respuesta, 'id="botones-por-defecto"')

    def test_seccion_de_tiendas_con_publico_clientes_no_cuadra(self):
        respuesta = self.client.post(reverse("novedades:consola_crear"), self.datos(publico="clientes"))
        self.assertIn("es solo para tiendas", respuesta.context["form"].errors["destino"][0])

    def test_retirado_pide_que_usar_en_su_lugar(self):
        respuesta = self.client.post(reverse("novedades:consola_crear"), self.datos(tipo="retirado", destino=""))
        self.assertIn("qué usar en su lugar", respuesta.context["form"].errors["destino"][0])

    def test_maximo_2_chips_activos(self):
        publicar(destino="qr", chip_nuevo=True, publico=Novedad.Publico.TIENDAS)
        publicar(destino="ventas", chip_nuevo=True, publico=Novedad.Publico.TIENDAS)
        respuesta = self.client.post(reverse("novedades:consola_crear"), self.datos(chip_nuevo="on"))
        self.assertIn("Ya hay 2 chips", respuesta.context["form"].errors["chip_nuevo"][0])

    def test_destino_inexistente_se_rechaza(self):
        respuesta = self.client.post(reverse("novedades:consola_crear"), self.datos(destino="pagina-falsa"))
        self.assertIn("destino", respuesta.context["form"].errors)

    def test_retirar_y_volver_a_publicar(self):
        novedad = publicar()
        self.client.post(reverse("novedades:consola_retirar", args=[novedad.pk]))
        self.assertTrue(Novedad.objects.get().retirada)
        self.assertEqual(list(bandeja.novedades_para(self.cliente)), [])
        self.client.post(reverse("novedades:consola_retirar", args=[novedad.pk]))
        self.assertFalse(Novedad.objects.get().retirada)

    def test_eliminar_definitivamente_borra_lecturas_y_anota_en_historial(self):
        novedad = publicar(titulo="Con error")
        bandeja.marcar_leidas(self.cliente)
        self.client.post(reverse("novedades:consola_eliminar", args=[novedad.pk]))
        self.assertFalse(Novedad.objects.exists())
        self.assertFalse(Lectura.objects.exists())
        accion = AccionAdmin.objects.get(tipo=AccionAdmin.Tipo.ELIMINAR_NOVEDAD)
        self.assertEqual(accion.objetivo, "Novedad «Con error»")

    def test_menu_de_la_consola_tiene_novedades(self):
        self.assertContains(self.client.get(reverse("panel_admin")), reverse("novedades:consola_lista"))

    def test_seccion_que_ya_no_existe_queda_sin_boton(self):
        novedad = publicar(destino="seccion-que-se-quito")
        self.assertEqual((novedad.url_destino, novedad.boton), ("", ""))
        self.assertEqual(bandeja.items(self.cliente)[0].boton, "")


class LlevaASegunPublicoTests(BaseNovedades):
    """«Lleva a…» se ajusta a «¿A quién?» en el navegador; el formulario guarda los datos para eso."""

    def test_cada_seccion_dice_para_quien_es(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("novedades:consola_crear"))
        self.assertContains(respuesta, '<optgroup label="Para clientes" data-para="clientes">')
        self.assertContains(respuesta, 'value="qr" data-menu="Mi código QR" data-para="tiendas"')
        self.assertContains(respuesta, "data-aviso-destino")

    def test_lleva_a_usa_la_lista_con_el_diseno_de_la_pagina(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("novedades:consola_crear"))
        self.assertContains(respuesta, 'data-lista-elegante data-grupo-sueltas="Sin botón">')
        self.assertContains(respuesta, "js/lista_elegante.js")
