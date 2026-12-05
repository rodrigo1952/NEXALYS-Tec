from django.urls import path

from . import views

app_name = "tiendas"

urlpatterns = [
    path("registro/", views.registro_tienda, name="registro"),
    path("verificar/<str:token>/", views.verificar, name="verificar"),
    path("reenviar-verificacion/", views.reenviar_verificacion, name="reenviar"),
    path("verificar-codigo/", views.verificar_codigo, name="verificar_codigo"),
    path("panel/", views.panel, name="panel"),
    path("panel/editar/", views.editar, name="editar"),
    path("panel/logo/", views.cambiar_logo, name="logo"),
    path("panel/qr/", views.qr_cartel, name="qr"),
    path("panel/qr.<str:formato>", views.qr_descargar, name="qr_descargar"),
    path("cercanas/", views.cercanas, name="cercanas"),
    path("<int:pk>/", views.perfil, name="perfil"),
    path("<int:pk>/horario/", views.horario_reloj, name="horario_reloj"),
]
