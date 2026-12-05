import re
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import transaction
from django.db.models import Case, IntegerField, Max, Q, Value, When
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from cuentas.estilos import CampoSoles, Contador, EstiloBootstrapMixin
from inventario.models import FichaInventario
from tiendas.models import Tienda

from .colores import COLOR_MARCA_POR_DEFECTO, CONTRASTE_MINIMO, PATRON_COLOR, contraste_con_blanco
from .models import (
    EXTENSIONES_IMAGEN,
    MAX_DESTACADOS,
    MAX_FOTOS_EXTRA,
    PRECIO_MINIMO,
    Categoria,
    FotoProducto,
    Marca,
    Producto,
    borrar_archivo_al_confirmar,
    validar_tamano_imagen,
)


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """Permite elegir varias imágenes a la vez; cada una se valida por separado."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        limpiar_una = super().clean
        if isinstance(data, (list, tuple)):
            return [limpiar_una(archivo, initial) for archivo in data]
        return [limpiar_una(data, initial)] if data else []


NOMBRES_GENERICOS = ("Otra", "Otro", "Otros", "Otras")


def _otros_al_final(queryset):
    """Ordena por nombre (sin importar mayúsculas: "realme" junto a la R) y deja "Otra"/"Otros" al final."""
    return queryset.annotate(
        orden_generica=Case(When(nombre__in=NOMBRES_GENERICOS, then=Value(1)), default=Value(0), output_field=IntegerField())
    ).order_by("orden_generica", Lower("nombre"))


class ProductoForm(EstiloBootstrapMixin, forms.ModelForm):
    """Formulario del CRUD de productos (CU-03). La tienda la asigna el sistema, no el usuario."""

    # Control de concurrencia (bloqueo optimista): guarda la fecha de la última
    # modificación del producto cuando se abrió el formulario. Si al guardar ya no
    # coincide (otra pestaña lo editó o una venta cambió su stock), se avisa en vez
    # de sobrescribir los datos nuevos con los viejos.
    version = forms.CharField(widget=forms.HiddenInput, required=False)

    fotos_nuevas = MultipleImageField(
        label="Fotos adicionales",
        required=False,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_IMAGEN), validar_tamano_imagen],
        help_text=f"Opcional. Puedes elegir varias a la vez; hasta {MAX_FOTOS_EXTRA} fotos además de la principal.",
    )
    eliminar_fotos = forms.ModelMultipleChoiceField(
        label="Quitar fotos",
        queryset=FotoProducto.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    # "Hacer principal": la foto adicional elegida pasa a ser la principal y la principal
    # pasa a las adicionales (se aplica al guardar).
    principal_foto = forms.IntegerField(widget=forms.HiddenInput, required=False)
    # Orden de las fotos adicionales (ids separados por comas) cuando se arrastran para
    # cambiarlas de lugar. Es el orden en que el cliente las ve después de la principal.
    orden_fotos = forms.CharField(widget=forms.HiddenInput, required=False, max_length=200)
    # Galería (static/js/galeria_producto.js): el ORDEN FINAL de todas las fotos, la primera es la
    # principal. Fichas separadas por comas: «p» = la foto principal actual, «f12» = la foto
    # adicional 12, «n0» = la primera de «fotos_nuevas». «ninguna» = sin fotos. Vacío = no se usó
    # la galería (se aplican los campos de antes: imagen, eliminar_fotos, principal_foto, etc.).
    galeria_plan = forms.CharField(widget=forms.HiddenInput, required=False, max_length=200)

    # Precio de compra: dato PRIVADO de la tienda (es el "costo" de la ficha de inventario).
    # No es un campo de Producto: se guarda en la ficha. Se edita aquí o en la ficha; es el mismo dato.
    precio_compra = forms.DecimalField(
        label="Precio de compra (S/)", required=False, min_value=Decimal("0"), max_digits=10, decimal_places=2,
        widget=CampoSoles(attrs={"step": "0.01", "min": "0"}),
        help_text="Opcional. Solo tú lo ves; sirve para calcular tu ganancia.",
    )
    # Stock mínimo: también es de la ficha de inventario (el mismo dato, editable aquí o en la ficha).
    stock_minimo = forms.IntegerField(
        label="Stock mínimo", required=False, min_value=0,
        widget=Contador(attrs={"min": "0", "placeholder": "0"}),
        help_text="Te avisamos cuando el stock llegue a este número. 0 = sin aviso.",
    )

    # Código interno (SKU): también es de la ficha. Sirve para buscar el producto o escanearlo.
    codigo = forms.CharField(
        label="Código interno", required=False, max_length=40,
        widget=forms.TextInput(attrs={"placeholder": "Ej.: LAP-ASUS-01", "autocomplete": "off"}),
        help_text="Opcional. El código que usas en tu tienda (o el del código de barras). Solo tú lo ves.",
    )

    field_order = [
        "nombre", "categoria", "marca", "codigo", "precio_compra", "precio", "precio_oferta", "oferta_hasta",
        "stock", "stock_minimo", "descripcion", "imagen", "fotos_nuevas", "activo", "destacado",
    ]

    class Meta:
        model = Producto
        fields = [
            "nombre", "categoria", "marca", "precio", "precio_oferta", "oferta_hasta",
            "stock", "descripcion", "imagen", "activo", "destacado",
        ]
        labels = {"imagen": "Foto principal", "precio": "Precio de venta (S/)", "stock": "Stock actual"}
        help_texts = {
            "stock": "Unidades que tienes hoy.",
            "precio_oferta": "Opcional. Menor que el precio de venta.",
            "oferta_hasta": "Opcional. Vacío = hasta que la quites.",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "precio": CampoSoles(attrs={"step": "0.01", "min": str(PRECIO_MINIMO)}),
            "precio_oferta": CampoSoles(attrs={"step": "0.01", "min": str(PRECIO_MINIMO)}),
            # Calendario de NEXALYS en computadora (static/js/calendario.js); en el celular, el del teléfono.
            "oferta_hasta": forms.DateInput(attrs={"type": "date", "data-calendario": "oferta"}, format="%Y-%m-%d"),
            "stock": Contador(attrs={"min": "0"}),
        }

    def __init__(self, *args, tienda, **kwargs):
        super().__init__(*args, **kwargs)
        self.tienda = tienda
        self.instance.tienda = tienda
        # Solo se ofrecen categorías y marcas activas (más la que ya tenía el producto).
        # "Otros" y "Otra" van al final, para que la tienda primero busque la correcta.
        self.fields["categoria"].queryset = _otros_al_final(Categoria.objects.filter(
            Q(activa=True) | Q(pk=self.instance.categoria_id)
        ))
        self.fields["marca"].queryset = _otros_al_final(Marca.objects.filter(
            Q(activa=True) | Q(pk=self.instance.marca_id)
        ))
        # La oferta no puede terminar en un día que ya pasó (el calendario los muestra en gris).
        self.fields["oferta_hasta"].widget.attrs["min"] = timezone.localdate().isoformat()
        self.fields["categoria"].empty_label = "Selecciona una categoría"
        self.fields["marca"].empty_label = "Selecciona una marca"
        # Lista con buscador (static/js/lista_buscable.js): se escribe el nombre o la inicial.
        self.fields["categoria"].widget.attrs["data-buscable"] = "Escribe la categoría…"
        self.fields["marca"].widget.attrs["data-buscable"] = "Escribe la marca o su inicial…"
        # Las fotos que se pueden quitar se dibujan aparte, con su miniatura (producto_form.html).
        self.fields["eliminar_fotos"].aparte = True
        # Precio de compra y de venta en una misma fila (ver _campos_formulario.html).
        # Lo mismo con la oferta y su fecha, y con el stock actual y el mínimo.
        for inicio, fin in (("categoria", "marca"), ("precio_compra", "precio"), ("precio_oferta", "oferta_hasta"),
                            ("stock", "stock_minimo")):
            self.fields[inicio].fila = "inicio"
            self.fields[fin].fila = "fin"
        # Las fotos se manejan en la galería (catalogo/_galeria_producto.html), arriba del formulario.
        for nombre in ("imagen", "fotos_nuevas"):
            self.fields[nombre].aparte = True
        # «Publicado» y «Destacado» se ven como tarjetas con interruptor (_campos_formulario.html).
        self.fields["activo"].interruptor = {
            "si": "Sí: se ve en el catálogo", "no": "No: está oculto, los clientes no lo ven",
            "icono": "eye-fill", "icono_no": "eye-slash", "color": "verde",
        }
        self.fields["destacado"].interruptor = {
            "si": "Sí: aparece entre los destacados del inicio", "no": "No: no aparece entre los destacados",
            "icono": "star-fill", "icono_no": "star", "color": "ambar",
        }
        for nombre in ("activo", "destacado"):
            self.fields[nombre].widget.attrs["role"] = "switch"
        # Uno al lado del otro (en el celular, uno debajo del otro), con una ayuda corta.
        self.fields["activo"].fila, self.fields["destacado"].fila = "inicio", "fin"
        self.fields["activo"].help_text = "Desmárcalo para ocultarlo sin eliminarlo."
        self.fields["destacado"].help_text = "Máximo 3 por tienda."
        if self.instance.pk:
            self.fields["version"].initial = self.instance.actualizado.isoformat()
            self.fields["eliminar_fotos"].queryset = self.instance.fotos.all()
            # Al editar, las fotos se manejan en la galería con un botón para cada cambio
            # (producto_form.html): cambiar o quitar la principal, hacer principal, reemplazar,
            # quitar y agregar. Todo se aplica al presionar "Guardar".
            for nombre in ("imagen", "fotos_nuevas"):
                self.fields[nombre].aparte = True
            for foto in self.instance.fotos.all():
                campo = forms.ImageField(
                    required=False,
                    validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_IMAGEN), validar_tamano_imagen],
                )
                campo.aparte = True
                self.fields[f"reemplazar_{foto.pk}"] = campo
            # Al editar se muestra el costo actual (si hubo ingresos, es el costo promedio).
            ficha = FichaInventario.objects.filter(producto=self.instance).first()
            self.fields["precio_compra"].initial = ficha.costo if ficha else None
            self.fields["stock_minimo"].initial = ficha.stock_minimo if ficha else 0
            self.fields["codigo"].initial = ficha.codigo if ficha else ""
            # El stock solo se escribe al CREAR el producto (inventario inicial). Después cambia
            # únicamente con movimientos que tienen motivo (ventas, ingresos, ajustes y conteo),
            # así cada cambio queda explicado en el kardex. Al editar se muestra sin poder cambiarlo.
            stock = self.fields["stock"]
            stock.disabled = True
            stock.required = False
            stock.help_text = format_html(
                "Para cambiarlo usa <a href=\"{}\">Ajustar stock</a> o <a href=\"{}\">Registrar ingreso</a>: "
                "así el motivo queda en el <a href=\"{}\">kardex</a>.",
                reverse("inventario:ajuste_nuevo") + f"?producto={self.instance.pk}",
                reverse("inventario:ingreso_nuevo") + f"?producto={self.instance.pk}",
                reverse("inventario:kardex", args=[self.instance.pk]),
            )

    def clean(self):
        datos = super().clean()
        self._validar_oferta(datos)
        self._validar_destacado(datos)
        if datos.get("galeria_plan"):
            datos["plan_fotos"] = self._leer_plan(datos)
        else:
            self._validar_cantidad_de_fotos(datos)
            self._validar_principal(datos)
        self._validar_version(datos)
        return datos

    def galeria(self):
        """Fotos adicionales con su campo de reemplazo, para dibujar la galería al editar."""
        if not self.instance.pk:
            return []
        return [{"foto": foto, "reemplazo": self[f"reemplazar_{foto.pk}"]} for foto in self.instance.fotos.all()]

    def fotos_galeria(self):
        """Fotos actuales en orden (la primera es la principal), con la ficha que usa el plan."""
        if not self.instance.pk:
            return []
        fotos = [{"ficha": "p", "url": self.instance.imagen.url}] if self.instance.imagen else []
        return fotos + [{"ficha": f"f{foto.pk}", "url": foto.imagen.url} for foto in self.instance.fotos.all() if foto.imagen]

    def fotos_maximo(self):
        return MAX_FOTOS_EXTRA + 1  # la principal y las adicionales

    def fotos_libres(self):
        return MAX_FOTOS_EXTRA - (self.instance.fotos.count() if self.instance.pk else 0)

    def _leer_plan(self, datos):
        """Convierte «p,f12,n0» en [("p", None), ("f", 12), ("n", 0)] y revisa que sea posible."""
        texto = datos["galeria_plan"].strip()
        if texto == "ninguna":
            return []
        nuevas = datos.get("fotos_nuevas") or []
        propias = set(self.instance.fotos.values_list("pk", flat=True)) if self.instance.pk else set()
        plan, vistos = [], set()
        for ficha in [parte.strip() for parte in texto.split(",") if parte.strip()]:
            if ficha in vistos:
                continue
            vistos.add(ficha)
            if ficha == "p" and self.instance.pk and self.instance.imagen:
                plan.append(("p", None))
            elif ficha[:1] == "f" and ficha[1:].isdigit() and int(ficha[1:]) in propias:
                plan.append(("f", int(ficha[1:])))
            elif ficha[:1] == "n" and ficha[1:].isdigit() and int(ficha[1:]) < len(nuevas):
                plan.append(("n", int(ficha[1:])))
            else:
                self.add_error(None, "Las fotos cambiaron mientras editabas. Revisa la galería y vuelve a guardar.")
                return []
        if len(plan) > MAX_FOTOS_EXTRA + 1:
            self.add_error(None, f"Puedes tener hasta {MAX_FOTOS_EXTRA + 1} fotos en total (la principal y {MAX_FOTOS_EXTRA} más).")
        return plan

    def _validar_principal(self, datos):
        foto_id = datos.get("principal_foto")
        if not foto_id:
            return
        if not self.instance.pk or not self.instance.fotos.filter(pk=foto_id).exists():
            self.add_error(None, "La foto elegida como principal ya no existe. Vuelve a elegirla.")
        elif any(f.pk == foto_id for f in datos.get("eliminar_fotos") or []):
            self.add_error(None, "No puedes quitar la foto que elegiste como principal.")
        elif "imagen" in self.files or self.data.get(f"{self.add_prefix('imagen')}-clear"):
            self.add_error(None, "Elige solo un cambio para la foto principal: cambiarla, quitarla o usar una adicional.")

    def _validar_oferta(self, datos):
        precio, oferta, hasta = datos.get("precio"), datos.get("precio_oferta"), datos.get("oferta_hasta")
        if oferta is not None and precio is not None and oferta >= precio:
            self.add_error("precio_oferta", "El precio de oferta debe ser menor que el precio de venta.")
        if hasta and oferta is None:
            self.add_error("oferta_hasta", "Indica el precio de oferta o deja la fecha vacía.")
        # Solo se revisa si la tienda cambió la oferta: así una oferta vencida no impide editar lo demás.
        cambio = {"precio_oferta", "oferta_hasta"} & set(self.changed_data)
        if hasta and cambio and hasta < timezone.localdate():
            self.add_error("oferta_hasta", "La fecha de fin de la oferta no puede estar en el pasado.")

    def _validar_destacado(self, datos):
        if not datos.get("destacado"):
            return
        otros = Producto.objects.filter(tienda=self.tienda, destacado=True)
        if self.instance.pk:
            otros = otros.exclude(pk=self.instance.pk)
        if otros.count() >= MAX_DESTACADOS:
            self.add_error(
                "destacado",
                f"Ya tienes {MAX_DESTACADOS} productos destacados. Quita uno para destacar este.",
            )

    def _validar_cantidad_de_fotos(self, datos):
        nuevas = len(datos.get("fotos_nuevas") or [])
        actuales = self.instance.fotos.count() if self.instance.pk else 0
        quitadas = len(datos.get("eliminar_fotos") or [])
        if actuales - quitadas + nuevas > MAX_FOTOS_EXTRA:
            self.add_error(
                "fotos_nuevas",
                f"Puedes tener hasta {MAX_FOTOS_EXTRA} fotos adicionales "
                f"(ahora tienes {actuales - quitadas} y quieres agregar {nuevas}).",
            )

    def _validar_version(self, datos):
        version = datos.get("version")
        if self.instance.pk and version:
            actual = Producto.objects.filter(pk=self.instance.pk).first()
            if actual is None or actual.actualizado.isoformat() != version:
                # La próxima vez que guarde, ya sabiendo los datos actuales, se acepta.
                self.data = self.data.copy()
                self.data["version"] = actual.actualizado.isoformat() if actual else ""
                datos_actuales = (
                    f" Datos actuales: precio S/ {actual.precio}, stock {actual.stock}." if actual else ""
                )
                raise ValidationError(
                    "Este producto cambió mientras lo editabas (otra pestaña o una venta modificó sus datos)."
                    f"{datos_actuales} Corrige lo que necesites y vuelve a guardar."
                )

    def save(self, commit=True):
        producto = super().save(commit=commit)
        if commit:
            self.guardar_fotos(producto)
            self.guardar_ficha(producto)
        return producto

    def guardar_ficha(self, producto):
        """
        Guarda en la ficha de inventario el precio de compra y el stock mínimo, solo los que
        la tienda cambió: así no se pisa el costo promedio que calculó un ingreso.
        """
        cambios = {}
        if "precio_compra" in self.changed_data:
            cambios["costo"] = self.cleaned_data.get("precio_compra")
        if "stock_minimo" in self.changed_data:
            cambios["stock_minimo"] = self.cleaned_data.get("stock_minimo") or 0
        if "codigo" in self.changed_data:
            cambios["codigo"] = self.cleaned_data.get("codigo") or ""
        ficha = FichaInventario.objects.filter(producto=producto).first()
        if ficha is None:
            if not any(cambios.values()):
                return  # nada que guardar (vacío o 0)
            ficha = FichaInventario(producto=producto)
        if not cambios:
            return
        for campo, valor in cambios.items():
            setattr(ficha, campo, valor)
        ficha.save()

    def guardar_fotos(self, producto):
        if self.cleaned_data.get("galeria_plan"):
            self.aplicar_plan(producto, self.cleaned_data.get("plan_fotos") or [])
            return
        quitadas = {foto.pk for foto in self.cleaned_data.get("eliminar_fotos") or []}
        for foto in self.cleaned_data.get("eliminar_fotos") or []:
            foto.delete()  # la señal borra también el archivo
        # Reemplazar una foto adicional: se guarda la nueva y se borra el archivo anterior.
        for foto in producto.fotos.exclude(pk__in=quitadas):
            archivo = self.cleaned_data.get(f"reemplazar_{foto.pk}")
            if archivo:
                borrar_archivo_al_confirmar(foto.imagen)
                foto.imagen = archivo
                foto.save()
        self.ordenar_fotos(producto)
        siguiente = (producto.fotos.aggregate(maximo=Max("orden"))["maximo"] or 0) + 1
        for posicion, archivo in enumerate(self.cleaned_data.get("fotos_nuevas") or []):
            FotoProducto.objects.create(producto=producto, imagen=archivo, orden=siguiente + posicion)
        self.hacer_principal(producto, self.cleaned_data.get("principal_foto"))

    def aplicar_plan(self, producto, plan):
        """
        Deja las fotos en el orden del plan: la primera es la principal y las demás, adicionales.
        Las fotos que ya existían solo cambian de lugar (se cambia el nombre del archivo en la base
        de datos, sin volver a subirlo); las que no están en el plan se borran. Al terminar, cada
        archivo se mueve a su carpeta y toma el nombre que le corresponde (reubicar_producto).
        """
        nuevas = self.cleaned_data.get("fotos_nuevas") or []
        principal = Producto.objects.filter(pk=producto.pk).values_list("imagen", flat=True).first() or ""
        fotos = {foto.pk: foto for foto in producto.fotos.all()}
        # Las fotos nuevas se guardan primero como adicionales (así se optimizan y se nombran).
        filas_nuevas = {}
        for tipo, valor in plan:
            if tipo == "n":
                filas_nuevas[valor] = FotoProducto.objects.create(producto=producto, imagen=nuevas[valor], orden=0)
        nombres = [
            principal if tipo == "p" else fotos[valor].imagen.name if tipo == "f" else filas_nuevas[valor].imagen.name
            for tipo, valor in plan
        ]
        # Fotos adicionales que ya no están en el plan: se borran (la señal borra su archivo).
        en_plan = {valor for tipo, valor in plan if tipo == "f"}
        for pk, foto in fotos.items():
            if pk not in en_plan:
                foto.delete()
        filas = [fotos[valor] for tipo, valor in plan if tipo == "f"] + list(filas_nuevas.values())
        # La principal anterior que no siguió en el plan: se borra su archivo al confirmar.
        if principal and ("p", None) not in plan:
            almacenamiento = producto.imagen.storage
            transaction.on_commit(lambda: almacenamiento.delete(principal))
        Producto.objects.filter(pk=producto.pk).update(imagen=nombres[0] if nombres else "")
        producto.imagen.name = nombres[0] if nombres else ""
        # Cada fila toma el archivo que le toca, en orden. Si sobra una fila (porque su foto subió a
        # principal), se borra sin tocar el archivo.
        for posicion, fila in enumerate(filas, start=1):
            if posicion < len(nombres):
                FotoProducto.objects.filter(pk=fila.pk).update(imagen=nombres[posicion], orden=posicion)
            else:
                FotoProducto.objects.filter(pk=fila.pk).update(imagen="")
                FotoProducto.objects.get(pk=fila.pk).delete()
        from .reubicar import reubicar_producto

        transaction.on_commit(lambda: reubicar_producto(producto.pk))

    def ordenar_fotos(self, producto):
        """Guarda el nuevo orden de las fotos adicionales (solo las de este producto que siguen existiendo)."""
        texto = self.cleaned_data.get("orden_fotos") or ""
        ids = [int(parte) for parte in texto.split(",") if parte.strip().isdigit()]
        propias = set(producto.fotos.values_list("pk", flat=True))
        ids = [pk for pk in dict.fromkeys(ids) if pk in propias]  # sin repetidos ni ajenas
        if not ids:
            return
        # Las que no vinieron en la lista quedan al final, en su orden actual.
        resto = list(producto.fotos.exclude(pk__in=ids).values_list("pk", flat=True))
        for posicion, pk in enumerate(ids + resto, start=1):
            FotoProducto.objects.filter(pk=pk).update(orden=posicion)

    def hacer_principal(self, producto, foto_id):
        """
        Intercambia la foto principal con una adicional. Se cambian solo los nombres de los
        archivos (update), sin volver a subirlos; al terminar, se ordenan sus carpetas.
        """
        foto = producto.fotos.filter(pk=foto_id).first() if foto_id else None
        if foto is None:
            return
        principal = Producto.objects.filter(pk=producto.pk).values_list("imagen", flat=True).first() or ""
        nombre_foto = foto.imagen.name
        Producto.objects.filter(pk=producto.pk).update(imagen=nombre_foto)
        if principal:
            FotoProducto.objects.filter(pk=foto.pk).update(imagen=principal)
        else:
            # No había foto principal: la adicional sube y deja de estar entre las adicionales.
            FotoProducto.objects.filter(pk=foto.pk).update(imagen="")
            FotoProducto.objects.get(pk=foto.pk).delete()  # sin archivo: no se borra nada
        producto.imagen.name = nombre_foto
        from .reubicar import reubicar_producto

        transaction.on_commit(lambda: reubicar_producto(producto.pk))

    def clean_codigo(self):
        """Regla: el código interno no se repite dentro de la misma tienda (sin importar mayúsculas)."""
        codigo = (self.cleaned_data.get("codigo") or "").strip()
        if codigo:
            repetido = FichaInventario.objects.filter(producto__tienda=self.tienda, codigo__iexact=codigo)
            if self.instance.pk:
                repetido = repetido.exclude(producto=self.instance)
            if repetido.exists():
                raise ValidationError("Ya tienes otro producto con este código.")
        return codigo

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        if len(nombre) < 3:
            raise ValidationError("El nombre debe tener al menos 3 caracteres.")
        # Regla de negocio: una tienda no puede tener dos productos con el mismo nombre.
        repetidos = Producto.objects.filter(tienda=self.tienda, nombre__iexact=nombre)
        if self.instance.pk:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise ValidationError("Ya tienes un producto registrado con ese nombre.")
        return nombre


class BusquedaForm(EstiloBootstrapMixin, forms.Form):
    """CU-04 Buscar y filtrar productos."""

    ORDENES = [
        # Vacío = "Más relevantes": al buscar, primero lo que coincide en el nombre;
        # sin búsqueda, los más recientes.
        ("", "Más relevantes"),
        ("recientes", "Más recientes"),
        ("precio_asc", "Precio: menor a mayor"),
        ("precio_desc", "Precio: mayor a menor"),
        ("nombre", "Nombre (A-Z)"),
    ]

    # La búsqueda (q) llega desde el buscador del menú y la categoría desde la barra de categorías;
    # en el catálogo se conservan como campos ocultos. Marca y tienda admiten varias a la vez.
    q = forms.CharField(label="Buscar", required=False, max_length=100)
    categoria = forms.ModelChoiceField(
        label="Categoría", queryset=Categoria.objects.filter(activa=True), required=False, empty_label="Todas"
    )
    marca = forms.ModelMultipleChoiceField(label="Marca", queryset=Marca.objects.filter(activa=True), required=False)
    tienda = forms.ModelMultipleChoiceField(
        label="Tienda", queryset=Tienda.objects.filter(estado=Tienda.Estado.ACTIVA), required=False
    )
    precio_min = forms.DecimalField(label="Precio mín.", required=False, min_value=0, decimal_places=2)
    precio_max = forms.DecimalField(label="Precio máx.", required=False, min_value=0, decimal_places=2)
    orden = forms.ChoiceField(label="Ordenar por", choices=ORDENES, required=False)
    solo_ofertas = forms.BooleanField(label="Solo ofertas", required=False)
    en_stock = forms.BooleanField(label="En stock", required=False)
    destacados = forms.BooleanField(label="Destacados", required=False)

    def clean(self):
        datos = super().clean()
        minimo, maximo = datos.get("precio_min"), datos.get("precio_max")
        if minimo is not None and maximo is not None and minimo > maximo:
            raise ValidationError("El precio mínimo no puede ser mayor que el precio máximo.")
        return datos


class NombreUnicoForm(EstiloBootstrapMixin, forms.ModelForm):
    """Base para categorías y marcas (CU-07): el nombre no se repite, sin importar mayúsculas."""

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        if len(nombre) < 2:
            raise ValidationError("El nombre debe tener al menos 2 caracteres.")
        repetidos = self._meta.model.objects.filter(nombre__iexact=nombre)
        if self.instance.pk:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise ValidationError("Ya existe un registro con ese nombre.")
        return nombre


class SelectorIcono(forms.RadioSelect):
    """Los íconos se eligen tocándolos (cada opción muestra su dibujo y su nombre)."""

    template_name = "widgets/selector_icono.html"  # en catalogo/templates/widgets/


class CategoriaForm(NombreUnicoForm):
    class Meta:
        model = Categoria
        fields = ["nombre", "icono", "activa"]
        widgets = {"icono": SelectorIcono}
        help_texts = {
            "activa": "Si la desactivas, las tiendas ya no podrán elegirla en productos nuevos.",
            "icono": "Se ve junto al nombre en «Todas las categorías» del menú.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["icono"].required = False  # si no se elige, queda el ícono genérico

    def clean_icono(self):
        return self.cleaned_data.get("icono") or (self.instance.icono if self.instance.pk else "grid")


class SelectorColor(forms.TextInput):
    """Color de la etiqueta de la marca: selector, vista previa con el nombre y aviso de contraste (js/color_marca.js)."""

    input_type = "color"
    template_name = "widgets/selector_color.html"  # en catalogo/templates/widgets/


class MarcaForm(NombreUnicoForm):
    class Meta:
        model = Marca
        fields = ["nombre", "color", "activa"]
        widgets = {"color": SelectorColor}
        help_texts = {
            "activa": "Si la desactivas, las tiendas ya no podrán elegirla en productos nuevos.",
            "color": "Fondo de la etiqueta con el nombre de la marca en las tarjetas de producto. "
                     "El nombre va en blanco, así que el color debe ser oscuro para que se lea.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["color"].required = False  # si no se elige, queda el azul marino de NEXALYS

    def clean_color(self):
        color = (self.cleaned_data.get("color") or "").strip()
        if not color:
            return self.instance.color if self.instance.pk else COLOR_MARCA_POR_DEFECTO
        if not re.fullmatch(PATRON_COLOR, color):
            raise ValidationError("Escribe el color como #RRGGBB (por ejemplo #1428A0).")
        color = color.upper()
        contraste = contraste_con_blanco(color)
        if contraste < CONTRASTE_MINIMO:
            raise ValidationError(
                f"Con ese color el nombre en blanco no se lee bien (contraste {contraste:.1f} : 1; "
                f"el mínimo es {CONTRASTE_MINIMO:g} : 1). Elige un tono más oscuro."
            )
        return color


class MoverProductosForm(forms.Form):
    """Al eliminar una categoría o marca que tiene productos: a cuál pasan esos productos (nov 2026)."""

    destino = forms.ModelChoiceField(queryset=Categoria.objects.none(), empty_label=None)

    def __init__(self, modelo, registro, singular, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo las activas: pasar productos a una desactivada los dejaría otra vez fuera del menú y los filtros.
        opciones = _otros_al_final(modelo.objects.filter(activa=True).exclude(pk=registro.pk))
        campo = self.fields["destino"]
        campo.queryset = opciones
        campo.label = f"Pasar sus productos a la {singular}"
        campo.widget.attrs["class"] = "form-select"
        generica = opciones.filter(nombre__in=NOMBRES_GENERICOS).first()
        if generica is not None:
            campo.initial = generica.pk
