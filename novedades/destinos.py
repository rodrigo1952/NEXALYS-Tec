"""
A dónde puede llevar el botón de una novedad («Lleva a…» en la consola).

Es una lista fija en el código, y no un enlace que se escribe a mano, para que:
- el botón no se rompa si cambia la dirección de una página (se arma con reverse());
- nadie pueda poner un enlace a otro sitio dentro de un aviso que parece oficial;
- el botón solo lo vea quien puede entrar a esa sección.

Para agregar una sección: una línea más en DESTINOS. Si un día se quita una (su clave ya no está
aquí), las novedades viejas que llevaban ahí se quedan sin botón y sin chip «Nuevo», sin errores.
"""

from dataclasses import dataclass

from django.urls import NoReverseMatch, reverse

TIENDAS, CLIENTES, TODOS = "tiendas", "clientes", "todos"


@dataclass(frozen=True)
class Destino:
    nombre: str          # lo que se ve en la lista de la consola
    vista: str           # nombre de la URL de Django
    para: str            # quién puede entrar: tiendas, clientes o todos
    consulta: str = ""   # ?algo=… que se agrega a la dirección
    menu: str = ""       # entrada principal del menú con el chip «Nuevo» (por defecto, la misma clave)
    activa: bool = False  # solo tiendas ACTIVAS (las vistas con tienda_requerida())
    chip: bool = True    # False: no hay un lugar del menú donde mostrar el chip «Nuevo»


DESTINOS = {
    # Para tiendas
    "mis_productos": Destino("Mis productos", "catalogo:mis_productos", TIENDAS, activa=True),
    "ofertas_vencidas": Destino("Mis productos → Oferta vencida", "catalogo:mis_productos", TIENDAS,
                                "?ver=oferta_vencida", menu="mis_productos", activa=True),
    "resumen": Destino("Mis productos → Resumen", "inventario:resumen", TIENDAS, menu="mis_productos", activa=True),
    "ventas": Destino("Mis productos → Ventas", "inventario:ventas", TIENDAS, menu="mis_productos", activa=True),
    "ingresos": Destino("Mis productos → Ingresos", "inventario:ingresos", TIENDAS, menu="mis_productos", activa=True),
    "ajustes": Destino("Mis productos → Ajustes y conteo", "inventario:ajustes", TIENDAS, menu="mis_productos", activa=True),
    "proveedores": Destino("Mis productos → Proveedores", "inventario:proveedores", TIENDAS, menu="mis_productos", activa=True),
    "qr": Destino("Mi código QR", "tiendas:qr", TIENDAS, activa=True),
    "datos_tienda": Destino("Datos de mi tienda", "tiendas:panel", TIENDAS),
    "reclamos_tienda": Destino("Libro de Reclamaciones de mi tienda", "reclamos:tienda_lista", TIENDAS, chip=False),
    # Para clientes
    "favoritos": Destino("Mis favoritos", "favoritos:lista", CLIENTES),
    # Para todos
    "catalogo": Destino("Catálogo", "catalogo:catalogo", TODOS),
    "ofertas": Destino("Catálogo → Ofertas", "catalogo:catalogo", TODOS, "?solo_ofertas=on", menu="catalogo"),
    "cercanas": Destino("Tiendas cercanas", "tiendas:cercanas", TODOS),
    "mi_cuenta": Destino("Mi cuenta", "mi_cuenta", TODOS),
    "ayuda": Destino("Ayuda y soporte", "ayuda", TODOS),
}

GRUPOS = ((TIENDAS, "Para tiendas"), (CLIENTES, "Para clientes"), (TODOS, "Para todos"))


def opciones():
    """Opciones agrupadas para la lista «Lleva a…» de la consola."""
    lista = [("", "— Ninguna (sin botón) —")]
    for para, titulo in GRUPOS:
        lista.append((titulo, [(clave, d.nombre) for clave, d in DESTINOS.items() if d.para == para]))
    return lista


def obtener(clave):
    return DESTINOS.get(clave or "")


def url(clave):
    """Dirección del destino, o "" si ya no existe."""
    destino = obtener(clave)
    if destino is None:
        return ""
    try:
        return reverse(destino.vista) + destino.consulta
    except NoReverseMatch:
        return ""


def lugares_del_chip(clave):
    """Entradas del menú donde se ve el chip «Nuevo» de ese destino: la suya y la principal (si es otra)."""
    destino = obtener(clave)
    if destino is None or not destino.chip:
        return set()
    return {clave, destino.menu or clave}


def puede_entrar(perfil, clave):
    """¿Esta persona (ver roles.perfil) puede abrir ese destino?"""
    destino = obtener(clave)
    if destino is None:
        return False
    if destino.para == TIENDAS:
        return perfil.tienda is not None and (not destino.activa or perfil.tienda_activa)
    if destino.para == CLIENTES:
        return perfil.es_cliente
    return True


def texto_boton(clave, propio=""):
    if propio:
        return propio
    destino = obtener(clave)
    if destino is None:
        return ""
    return "Ir a " + destino.nombre.split(" → ")[-1]
