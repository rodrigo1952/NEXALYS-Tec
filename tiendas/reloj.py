"""
Reloj del horario del local (dic 2026): opción A mejorada, en el perfil público de la tienda.

Todo se calcula aquí, en el servidor, con la hora de Perú (TIME_ZONE = America/Lima). La plantilla
(templates/tiendas/_reloj_horario.html) solo dibuja lo que devuelve reloj_del_dia(), y
static/js/reloj_horario.js vuelve a pedir el reloj cada minuto (vista tiendas:horario_reloj).

El reloj es de 24 horas con el mediodía arriba: la mañana queda a la izquierda y la tarde a la derecha.
Estados: abierto, pronto (abierto y cierra en 30 min o menos), refrigerio, cerrado (abre más tarde, ya
cerró o hoy no abre). Debe coincidir siempre con Tienda.estado_atencion() (lo revisa una prueba).
"""

import math
from datetime import datetime, timedelta

from django.utils import timezone

from .models import HorarioDia, a_las, hora_12

MINUTOS_CIERRA_PRONTO = 30

# Medidas del dibujo (viewBox 0 0 220 220).
CENTRO = 110
RADIO = 72


def _punto(horas, radio=RADIO):
    """Posición en el anillo: 12 del mediodía arriba, 6 p. m. a la derecha, medianoche abajo."""
    angulo = (horas - 12) / 24 * 2 * math.pi
    return round(CENTRO + radio * math.sin(angulo), 1), round(CENTRO - radio * math.cos(angulo), 1)


def _horas(hora):
    return hora.hour + hora.minute / 60


def _arco(inicio, fin):
    """Trazo SVG del anillo entre dos horas del día (en el sentido del reloj)."""
    x1, y1 = _punto(_horas(inicio))
    x2, y2 = _punto(_horas(fin))
    grande = 1 if (_horas(fin) - _horas(inicio)) % 24 > 12 else 0
    return f"M{x1} {y1} A{RADIO} {RADIO} 0 {grande} 1 {x2} {y2}"


def hora_corta(hora):
    """time(9, 0) -> '9 a. m.'; time(9, 30) -> '9:30 a. m.' (para las marcas del reloj)."""
    texto = hora_12(hora)
    return texto.replace(":00 ", " ")


def _etiqueta(hora):
    x, y = _punto(_horas(hora), RADIO + 24)
    if x > CENTRO + 20:
        ancla = "start"
    elif x < CENTRO - 20:
        ancla = "end"
    else:
        ancla = "middle"
    x1, y1 = _punto(_horas(hora), RADIO + 9)
    x2, y2 = _punto(_horas(hora), RADIO + 14)
    return {"x": x, "y": round(y + 4, 1), "ancla": ancla, "texto": hora_corta(hora),
            "linea": {"x1": x1, "y1": y1, "x2": x2, "y2": y2}}


def _duracion(minutos):
    """135 -> '2 h 15 min'; 120 -> '2 h'; 45 -> '45 min'; 0 -> '1 min'."""
    minutos = max(int(minutos), 1)
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas} h {resto} min" if resto else f"{horas} h"


def _minutos_entre(ahora, otro):
    return math.ceil((otro - ahora).total_seconds() / 60)


def reloj_del_dia(tienda, ahora=None):
    """
    Datos para dibujar el reloj de hoy. Devuelve None si la tienda no registró su horario.
    Usa tienda.horarios.all() (conviene prefetch_related("horarios")).
    """
    por_dia = {h.dia: h for h in tienda.horarios.all() if h.abre is not None and h.cierra is not None}
    if not por_dia:
        return None
    ahora = timezone.localtime(ahora)
    hoy, hora = ahora.weekday(), ahora.time()
    horario_hoy = por_dia.get(hoy)
    tramos = [(i, f) for i, f in horario_hoy.tramos() if i < f] if horario_hoy else []

    def momento(dias, hora_del_dia):
        dia = (ahora + timedelta(days=dias)).date()
        return timezone.make_aware(datetime.combine(dia, hora_del_dia), ahora.tzinfo)

    estado, titulo, detalle, objetivo, para = "cerrado", "", "", None, ""
    actual = None  # índice del turno de ahora (o el próximo de hoy)
    for indice, (inicio, fin) in enumerate(tramos):
        if inicio <= hora < fin:
            actual = indice
            refrigerio_sigue = horario_hoy.tiene_refrigerio and fin == horario_hoy.descanso_inicio
            objetivo = momento(0, fin)
            para = "para el refrigerio" if refrigerio_sigue else "para que cierre"
            detalle = f"Cierra por refrigerio {a_las(fin)}" if refrigerio_sigue else f"Cierra {a_las(fin)}"
            if _minutos_entre(ahora, objetivo) <= MINUTOS_CIERRA_PRONTO:
                estado, titulo = "pronto", "Abierto · cierra pronto"
            else:
                estado, titulo = "abierto", "Abierto ahora"
            break
        if hora < inicio:
            actual = indice
            objetivo = momento(0, inicio)
            if horario_hoy.tiene_refrigerio and inicio == horario_hoy.descanso_fin:
                estado, titulo = "refrigerio", "Cerrado por refrigerio"
                detalle, para = f"Vuelve a abrir hoy {a_las(inicio)}", "para volver a abrir"
            else:
                titulo, detalle, para = "Cerrado ahora", f"Abre hoy {a_las(inicio)}", "para que abra"
            break

    if objetivo is None:
        # Ya cerró o hoy no abre: el próximo día que abre.
        for dias in range(1, 8):
            dia = (hoy + dias) % 7
            if dia in por_dia:
                cuando = "mañana" if dias == 1 else f"el {HorarioDia.Dia(dia).label.lower()}"
                titulo = "Cerrado ahora" if tramos else "Hoy no abre"
                detalle = f"Abre {cuando} {a_las(por_dia[dia].abre)}"
                objetivo, para = momento(dias, por_dia[dia].abre), "para que abra"
                break

    minutos = _minutos_entre(ahora, objetivo)
    if minutos < 24 * 60:
        numero, sub = _duracion(minutos), para
        cuenta_movil = f"Faltan {_duracion(minutos)} {para}"
    else:
        # Abre en otro día: el centro muestra el día y la hora (sin cuenta regresiva).
        numero = HorarioDia.Dia(objetivo.weekday()).label
        sub = f"a las {hora_12(objetivo.time())}"
        cuenta_movil = ""
    lineas_sub = sub.split(" ", 2)
    sub_lineas = [" ".join(lineas_sub[:2]), lineas_sub[2]] if len(lineas_sub) == 3 else [sub]

    nombres = ["Mañana", "Tarde"] if len(tramos) == 2 else ["Horario"]
    abierto_ahora = estado in ("abierto", "pronto")
    arcos, tramos_hoy = [], []
    for indice, (inicio, fin) in enumerate(tramos):
        pasado = fin <= hora
        clase = "on" if indice == actual else "otro"
        arcos.append({"d": _arco(inicio, fin), "clase": clase})
        tramos_hoy.append({"nombre": nombres[indice], "texto": f"{hora_12(inicio)} – {hora_12(fin)}",
                           "on": indice == actual, "pasado": pasado})

    refrigerio = None
    marcas = []
    if tramos:
        horas_marca = [tramos[0][0]]
        if len(tramos) == 2:
            refrigerio = _arco(tramos[0][1], tramos[1][0])
            # Si el refrigerio es corto (menos de 1 h 30 min), una sola marca para no encimar los textos.
            if _horas(tramos[1][0]) - _horas(tramos[0][1]) >= 1.5:
                horas_marca += [tramos[0][1], tramos[1][0]]
            else:
                horas_marca += [tramos[0][1]]
        horas_marca.append(tramos[-1][1])
        marcas = [_etiqueta(h) for h in horas_marca]

    x, y = _punto(_horas(hora))
    return {
        "estado": estado,
        "abierto": abierto_ahora,
        "titulo": titulo,
        "detalle": detalle,
        "numero": numero,
        "numero_largo": len(numero) > 7,
        "sub_lineas": sub_lineas,
        "cuenta_movil": cuenta_movil,
        "hora": hora_12(hora),
        "dia": HorarioDia.Dia(hoy).label,
        "arcos": arcos,
        "refrigerio": refrigerio,
        "marcas": marcas,
        "ahora": {"x": x, "y": y},
        "tramos_hoy": tramos_hoy,
        "turno_leyenda": "Turno de ahora" if abierto_ahora else "Próximo turno",
        "hay_otro_turno": len(tramos) == 2,
        "hay_turno_marcado": actual is not None,
        "centro": CENTRO,
        "radio": RADIO,
    }
