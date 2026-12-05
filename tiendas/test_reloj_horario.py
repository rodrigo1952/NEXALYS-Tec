"""
Reloj del horario del local (dic 2026, tiendas/reloj.py): opción A mejorada.
Mediodía arriba, refrigerio en ámbar, horas de la tienda, cuenta en el centro, «Cierra pronto»,
se actualiza solo, leyenda con los colores del reloj, WhatsApp más honesto y los casos que faltaban.
Ejecutar con:  python manage.py test tiendas.test_reloj_horario
"""

from datetime import datetime, time, timedelta
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import HorarioDia
from .reloj import CENTRO, RADIO, _duracion, _punto, hora_corta, reloj_del_dia
from .tests import crear_tienda


def el_jueves(hora, minuto=0, dia=3):
    """Jueves 3/12/2026 (domingo = 6/12), hora de Perú."""
    return timezone.make_aware(datetime(2026, 12, dia, hora, minuto))


class RelojTests(TestCase):
    """Lunes a sábado 9:00 a. m. – 8:00 p. m. con refrigerio de 1:00 a 3:00 p. m.; domingo solo la mañana."""

    def setUp(self):
        self.tienda = crear_tienda()
        for dia in range(6):
            HorarioDia.objects.create(tienda=self.tienda, dia=dia, abre=time(9), cierra=time(20),
                                      descanso_inicio=time(13), descanso_fin=time(15))
        HorarioDia.objects.create(tienda=self.tienda, dia=6, abre=time(9), cierra=time(13))

    def reloj(self, hora, minuto=0, dia=3):
        return reloj_del_dia(self.tienda, el_jueves(hora, minuto, dia))

    def test_mediodia_arriba(self):
        self.assertEqual(_punto(12), (CENTRO, CENTRO - RADIO))   # mediodía arriba
        self.assertEqual(_punto(0), (CENTRO, CENTRO + RADIO))    # medianoche abajo
        self.assertLess(_punto(9)[0], CENTRO)                     # la mañana a la izquierda
        self.assertGreater(_punto(16)[0], CENTRO)                 # la tarde a la derecha

    def test_abierto_con_cuenta_en_el_centro(self):
        r = self.reloj(10, 40)
        self.assertEqual(r["estado"], "abierto")
        self.assertEqual(r["titulo"], "Abierto ahora")
        self.assertEqual(r["detalle"], "Cierra por refrigerio a la 1:00 p. m.")
        self.assertEqual(r["numero"], "2 h 20 min")
        self.assertEqual(r["sub_lineas"], ["para el", "refrigerio"])
        self.assertEqual([a["clase"] for a in r["arcos"]], ["on", "otro"])
        self.assertEqual(r["turno_leyenda"], "Turno de ahora")

    def test_cierra_pronto_desde_los_30_minutos(self):
        self.assertEqual(self.reloj(12, 29)["estado"], "abierto")
        r = self.reloj(12, 30)
        self.assertEqual(r["estado"], "pronto")
        self.assertEqual(r["titulo"], "Abierto · cierra pronto")
        self.assertEqual(r["numero"], "30 min")
        self.assertEqual(self.reloj(19, 50)["sub_lineas"], ["para que", "cierre"])

    def test_refrigerio_en_ambar_y_cuenta_para_volver(self):
        r = self.reloj(13, 30)
        self.assertEqual(r["estado"], "refrigerio")
        self.assertEqual(r["detalle"], "Vuelve a abrir hoy a las 3:00 p. m.")
        self.assertEqual(r["numero"], "1 h 30 min")
        self.assertEqual(r["sub_lineas"], ["para volver", "a abrir"])
        self.assertTrue(r["refrigerio"])
        self.assertEqual([a["clase"] for a in r["arcos"]], ["otro", "on"])
        self.assertEqual(r["turno_leyenda"], "Próximo turno")
        self.assertTrue(r["tramos_hoy"][0]["pasado"])

    def test_horas_de_la_tienda_en_el_anillo(self):
        self.assertEqual([m["texto"] for m in self.reloj(10)["marcas"]], ["9 a. m.", "1 p. m.", "3 p. m.", "8 p. m."])
        self.assertEqual(hora_corta(time(8, 30)), "8:30 a. m.")

    def test_refrigerio_corto_una_sola_marca(self):
        HorarioDia.objects.filter(tienda=self.tienda, dia=3).update(descanso_inicio=time(13), descanso_fin=time(14))
        self.assertEqual([m["texto"] for m in self.reloj(10)["marcas"]], ["9 a. m.", "1 p. m.", "8 p. m."])

    def test_antes_de_abrir_y_de_noche(self):
        r = self.reloj(7, 30)
        self.assertEqual((r["estado"], r["detalle"], r["numero"]), ("cerrado", "Abre hoy a las 9:00 a. m.", "1 h 30 min"))
        r = self.reloj(21)
        self.assertEqual((r["titulo"], r["detalle"], r["numero"]), ("Cerrado ahora", "Abre mañana a las 9:00 a. m.", "12 h"))
        self.assertFalse(r["hay_turno_marcado"])

    def test_dia_que_no_abre(self):
        otra = crear_tienda("tienda2", "Tienda Dos", "922222222")
        for dia in range(5):
            HorarioDia.objects.create(tienda=otra, dia=dia, abre=time(8, 30), cierra=time(18))
        r = reloj_del_dia(otra, el_jueves(11, dia=5))  # sábado
        self.assertEqual((r["titulo"], r["detalle"]), ("Hoy no abre", "Abre el lunes a las 8:30 a. m."))
        self.assertEqual((r["numero"], r["sub_lineas"]), ("Lunes", ["a las", "8:30 a. m."]))  # más de un día: sin cuenta
        self.assertEqual(r["cuenta_movil"], "")
        self.assertEqual(r["arcos"], [])

    def test_sin_horario(self):
        self.assertIsNone(reloj_del_dia(crear_tienda("tienda3", "Tienda Tres", "933333333")))

    def test_duraciones(self):
        self.assertEqual([_duracion(m) for m in (0, 45, 60, 135)], ["1 min", "45 min", "1 h", "2 h 15 min"])

    def test_coincide_con_el_estado_de_atencion(self):
        # Toda la semana, cada 10 minutos: el reloj y el aviso de la tienda dicen lo mismo.
        inicio = el_jueves(0, dia=7)  # lunes 7/12/2026
        for paso in range(7 * 24 * 6):
            momento = inicio + timedelta(minutes=10 * paso)
            estado, r = self.tienda.estado_atencion(momento), reloj_del_dia(self.tienda, momento)
            with self.subTest(momento=momento):
                self.assertEqual(estado["abierto"], r["abierto"])
                self.assertEqual(estado["refrigerio"], r["estado"] == "refrigerio")


class PerfilConRelojTests(TestCase):
    def setUp(self):
        self.tienda = crear_tienda()
        for dia in range(6):
            HorarioDia.objects.create(tienda=self.tienda, dia=dia, abre=time(9), cierra=time(20),
                                      descanso_inicio=time(13), descanso_fin=time(15))
        self.url = reverse("tiendas:perfil", args=[self.tienda.pk])

    def en(self, hora, minuto=0):
        return mock.patch("django.utils.timezone.now", return_value=el_jueves(hora, minuto))

    def test_perfil_con_reloj_leyenda_y_whatsapp_honesto(self):
        with self.en(12, 40):
            respuesta = self.client.get(self.url)
        html = respuesta.content.decode()
        self.assertIn("reloj-horario--pronto", html)
        self.assertIn("Cierra pronto", html)
        self.assertIn("Se actualiza solo · hora de Perú", html)
        self.assertIn(f'data-reloj-horario="{reverse("tiendas:horario_reloj", args=[self.tienda.pk])}"', html)
        self.assertIn("js/reloj_horario.js", html)
        for texto in ("Turno de ahora", "Otro turno", "Refrigerio", "Cerrado", "Ahora"):
            self.assertIn(texto, html)
        self.assertIn("quizá te responda cuando vuelva a abrir", html)
        self.assertNotIn("Te responderán en su horario", html)

    def test_el_reloj_solo_se_actualiza(self):
        url = reverse("tiendas:horario_reloj", args=[self.tienda.pk])
        with self.en(13, 30):
            respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("no-cache", respuesta["Cache-Control"])
        self.assertContains(respuesta, "reloj-horario--refrigerio")
        self.assertContains(respuesta, "1 h 30 min")
        self.assertNotContains(respuesta, "<html")  # solo el reloj, no la página entera
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_tienda_sin_horario(self):
        otra = crear_tienda("tienda2", "Tienda Dos", "922222222")
        respuesta = self.client.get(reverse("tiendas:perfil", args=[otra.pk]))
        self.assertContains(respuesta, "Aún no publicó su horario")
        self.assertNotContains(respuesta, "js/reloj_horario.js")

    def test_tienda_suspendida_no_muestra_el_reloj(self):
        self.tienda.estado = self.tienda.Estado.SUSPENDIDA
        self.tienda.save()
        self.assertEqual(self.client.get(reverse("tiendas:horario_reloj", args=[self.tienda.pk])).status_code, 404)
