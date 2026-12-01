"""Dic 2026: bandeja de Novedades (novedades de la página, lecturas y avisos personales)."""

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Novedad",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("titulo", models.CharField(max_length=70, verbose_name="título")),
                ("texto", models.CharField(max_length=160, verbose_name="explicación corta")),
                ("tipo", models.CharField(choices=[("nuevo", "Nuevo"), ("mejora", "Mejora"), ("arreglo", "Arreglo"), ("proximo", "Próximo cambio"), ("retirado", "Retirado")], default="nuevo", max_length=10, verbose_name="tipo")),
                ("publico", models.CharField(choices=[("todos", "Todos"), ("tiendas", "Solo tiendas"), ("clientes", "Solo clientes")], default="todos", max_length=10, verbose_name="¿a quién?")),
                ("destino", models.CharField(blank=True, max_length=30, verbose_name="lleva a…")),
                ("texto_boton", models.CharField(blank=True, max_length=40, verbose_name="texto del botón")),
                ("chip_nuevo", models.BooleanField(default=False, verbose_name="mostrar el chip «Nuevo» en esa sección")),
                ("destacada", models.BooleanField(default=False, verbose_name="destacada (ventanita «¿Qué hay de nuevo?»)")),
                ("publicada_el", models.DateTimeField(default=django.utils.timezone.now, verbose_name="publicada el")),
                ("retirada_el", models.DateTimeField(blank=True, null=True, verbose_name="retirada el")),
                ("creada_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL, verbose_name="publicada por")),
            ],
            options={
                "verbose_name": "novedad",
                "verbose_name_plural": "novedades",
                "ordering": ["-publicada_el", "-pk"],
            },
        ),
        migrations.CreateModel(
            name="Lectura",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("leida_el", models.DateTimeField(blank=True, null=True, verbose_name="leída el")),
                ("oculta_el", models.DateTimeField(blank=True, null=True, verbose_name="quitada de su bandeja el")),
                ("chip_visto_el", models.DateTimeField(blank=True, null=True, verbose_name="entró a la sección el")),
                ("ventanita_vista_el", models.DateTimeField(blank=True, null=True, verbose_name="vio la ventanita el")),
                ("novedad", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lecturas", to="novedades.novedad")),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lecturas_novedades", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "lectura",
                "verbose_name_plural": "lecturas",
                "constraints": [models.UniqueConstraint(fields=("novedad", "usuario"), name="lectura_unica_por_usuario")],
            },
        ),
        migrations.CreateModel(
            name="AvisoPersonal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(choices=[("favorito", "Mis favoritos"), ("ofertas_vencidas", "Ofertas vencidas"), ("reclamo", "Libro de Reclamaciones")], max_length=20, verbose_name="tipo")),
                ("titulo", models.CharField(max_length=120, verbose_name="título")),
                ("texto", models.CharField(blank=True, max_length=200, verbose_name="texto")),
                ("url", models.CharField(blank=True, max_length=200, verbose_name="dirección del botón")),
                ("texto_boton", models.CharField(blank=True, max_length=40, verbose_name="texto del botón")),
                ("clave", models.CharField(max_length=80, verbose_name="clave")),
                ("creado_el", models.DateTimeField(default=django.utils.timezone.now, verbose_name="creado el")),
                ("leido_el", models.DateTimeField(blank=True, null=True, verbose_name="leído el")),
                ("oculto_el", models.DateTimeField(blank=True, null=True, verbose_name="quitado de la bandeja el")),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="avisos", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "aviso personal",
                "verbose_name_plural": "avisos personales",
                "ordering": ["-creado_el", "-pk"],
                "constraints": [models.UniqueConstraint(fields=("usuario", "clave"), name="aviso_unico_por_clave")],
            },
        ),
    ]
