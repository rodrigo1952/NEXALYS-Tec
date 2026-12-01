from django.urls import path

from . import consola, views

app_name = "novedades"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("marcar-leidas/", views.marcar_leidas, name="marcar_leidas"),
    path("vaciar/", views.vaciar, name="vaciar"),
    path("deshacer/", views.deshacer, name="deshacer"),
    path("<str:clase>/<int:pk>/ir/", views.ir, name="ir"),
    path("<str:clase>/<int:pk>/quitar/", views.quitar, name="quitar"),
    # Consola del administrador
    path("consola/", consola.lista, name="consola_lista"),
    path("consola/nueva/", consola.crear, name="consola_crear"),
    path("consola/<int:pk>/editar/", consola.editar, name="consola_editar"),
    path("consola/<int:pk>/retirar/", consola.retirar, name="consola_retirar"),
    path("consola/<int:pk>/eliminar/", consola.eliminar, name="consola_eliminar"),
]
