"""
Controles con el diseño de NEXALYS (dic 2026):
- Filtros de la consola con la lista de NEXALYS (js/lista_elegante.js; buscador con más de 8 opciones).
- Calendario de NEXALYS para «Oferta válida hasta», «Fecha de compra» y «Desde / hasta» del Resumen (js/calendario.js).
- Números sin flechas: precios y costos con «S/» delante; stock, cantidades y conteo con botones − / + (js/numeros.js).
- Django Admin con los colores, el logo y el enlace «Volver a la consola».
Ejecutar con:  python manage.py test cuentas.test_controles_nexalys
"""

from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalogo.forms import ProductoForm
from inventario.forms import AjusteForm, LineaIngresoForm, LineaVentaForm
from reclamos.forms import ReclamoForm
from tiendas.tests import crear_tienda

CLAVE = "ClaveSegura#2026"


def leer_estatico(ruta):
    encontrado = finders.find(ruta)
    assert encontrado, f"Falta static/{ruta}"
    with open(encontrado, encoding="utf-8") as archivo:
        return archivo.read()


class ArchivosTests(TestCase):
    def test_los_scripts_estan_en_todas_las_paginas(self):
        html = self.client.get(reverse("inicio")).content.decode()
        for nombre in ("lista_elegante", "calendario", "numeros"):
            with self.subTest(nombre):
                self.assertEqual(html.count(f"js/{nombre}.js"), 1)
                leer_estatico(f"js/{nombre}.js")

    def test_solo_en_computadora_la_lista_y_el_calendario(self):
        # En el celular quedan la lista y el calendario propios del teléfono.
        for nombre in ("lista_elegante", "calendario"):
            self.assertIn('matchMedia("(min-width: 768px) and (pointer: fine)")', leer_estatico(f"js/{nombre}.js"))

    def test_buscador_desde_nueve_opciones(self):
        js = leer_estatico("js/lista_elegante.js")
        self.assertIn("var CON_BUSCADOR = 8;", js)
        self.assertIn("totalOpciones > CON_BUSCADOR", js)
        self.assertIn("Sin resultados", js)

    def test_el_control_de_numeros_no_cambia_las_pildoras(self):
        # «contador» es el número de las píldoras de Mis productos: el control − / + usa «contador-num».
        css = leer_estatico("css/marca.css")
        self.assertNotIn("\n.contador{", css.replace("\r\n", "\n"))
        self.assertIn(".contador-num{", css)
        self.assertIn('class="contador-num"', str(ProductoForm(tienda=crear_tienda())["stock"]))

    def test_numeros_sin_flechas(self):
        css = leer_estatico("css/marca.css")
        self.assertIn("input[type=number]::-webkit-inner-spin-button{ -webkit-appearance: none;", css)
        self.assertIn("input[type=number]{ -moz-appearance: textfield; appearance: textfield; }", css)


class FiltrosConsolaTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@ejemplo.com", CLAVE)
        self.client.force_login(self.admin)

    def test_las_listas_de_los_filtros_usan_el_diseno(self):
        cuantas = {
            "administracion:historial": 1, "administracion:tiendas": 1,
            "administracion:productos": 3, "administracion:usuarios": 2,
        }
        for nombre, total in cuantas.items():
            with self.subTest(nombre):
                html = self.client.get(reverse(nombre)).content.decode()
                self.assertEqual(html.count("data-lista-elegante"), total)

    def test_el_script_se_carga_una_sola_vez_en_novedades(self):
        html = self.client.get(reverse("novedades:consola_crear")).content.decode()
        self.assertEqual(html.count("js/lista_elegante.js"), 1)


class CalendarioTests(TestCase):
    def test_oferta_sin_dias_pasados(self):
        campo = str(ProductoForm(tienda=crear_tienda())["oferta_hasta"])
        self.assertIn('data-calendario="oferta"', campo)
        self.assertIn(f'min="{timezone.localdate().isoformat()}"', campo)

    def test_fecha_de_compra_sin_dias_futuros(self):
        campo = str(ReclamoForm()["fecha_compra"])
        self.assertIn('data-calendario="compra"', campo)
        self.assertIn(f'max="{timezone.localdate().isoformat()}"', campo)

    def test_resumen_con_rango(self):
        tienda = crear_tienda()
        self.client.force_login(tienda.usuario)
        html = self.client.get(reverse("inventario:resumen")).content.decode()
        self.assertIn('data-calendario="desde" data-calendario-par="hasta"', html)
        self.assertIn('data-calendario="hasta" data-calendario-par="desde"', html)


class NumerosTests(TestCase):
    def setUp(self):
        self.tienda = crear_tienda()

    def assertSoles(self, campo):
        html = str(campo)
        self.assertIn('class="input-group campo-soles"', html)
        self.assertIn('<span class="input-group-text" aria-hidden="true">S/</span>', html)
        self.assertIn('inputmode="decimal"', html)

    def assertContador(self, campo):
        html = str(campo)
        self.assertIn("data-contador", html)
        self.assertIn('data-contador-paso="-1"', html)
        self.assertIn('data-contador-paso="1"', html)
        self.assertIn('inputmode="numeric"', html)

    def test_producto(self):
        form = ProductoForm(tienda=self.tienda)
        for nombre in ("precio", "precio_oferta", "precio_compra"):
            with self.subTest(nombre):
                self.assertSoles(form[nombre])
        for nombre in ("stock", "stock_minimo"):
            with self.subTest(nombre):
                self.assertContador(form[nombre])

    def test_venta_ingreso_y_ajuste(self):
        venta = LineaVentaForm(tienda=self.tienda)
        self.assertContador(venta["cantidad"])
        self.assertSoles(venta["precio"])
        ingreso = LineaIngresoForm(tienda=self.tienda)
        self.assertContador(ingreso["cantidad"])
        self.assertSoles(ingreso["costo"])
        self.assertContador(AjusteForm(tienda=self.tienda)["cantidad"])

    def test_monto_del_reclamo(self):
        self.assertSoles(ReclamoForm()["monto"])

    def test_los_valores_y_limites_se_mantienen(self):
        form = ProductoForm(tienda=self.tienda, initial={"stock": 10})
        html = str(form["stock"])
        self.assertIn('name="stock" value="10"', html)
        self.assertIn('min="0"', html)


class DjangoAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@ejemplo.com", CLAVE)
        self.client.force_login(self.admin)

    def test_colores_logo_y_volver_a_la_consola(self):
        respuesta = self.client.get(reverse("admin:index"))
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode()
        self.assertIn("css/admin_nexalys.css", html)
        self.assertIn("logo-marca logo-marca--caja", html)
        self.assertIn(f'href="{reverse("panel_admin")}" class="admin-nx__volver"', html)
        self.assertIn("Volver a la consola", html)
        leer_estatico("css/admin_nexalys.css")

    def test_siempre_en_modo_claro(self):
        html = self.client.get(reverse("admin:index")).content.decode()
        self.assertNotIn("admin/css/dark_mode.css", html)
        self.assertNotIn('class="theme-toggle"', html)
