"""Quién es la persona (para saber qué novedades y botones le tocan). Una sola consulta por pedido."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Perfil:
    tienda: object
    tienda_activa: bool
    es_cliente: bool
    es_admin: bool


def perfil(user):
    cache = getattr(user, "_perfil_novedades", None)
    if cache is not None:
        return cache
    from tiendas.models import Tienda

    tienda = getattr(user, "tienda", None)
    grupos = set(user.groups.values_list("name", flat=True))
    datos = Perfil(
        tienda=tienda,
        tienda_activa=tienda is not None and tienda.estado == Tienda.Estado.ACTIVA,
        es_cliente="Cliente" in grupos,
        es_admin=user.is_superuser or "Administrador" in grupos,
    )
    user._perfil_novedades = datos
    return datos
