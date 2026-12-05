from django import forms


class EstiloBootstrapMixin:
    """Agrega las clases de Bootstrap a todos los campos de un formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(widget, forms.CheckboxInput):
                clase = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                clase = "form-select"
            else:
                clase = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {clase}".strip()


class CampoSoles(forms.NumberInput):
    """
    Monto en soles (dic 2026): «S/» delante del número y sin las flechas del navegador
    (cuentas/templates/widgets/campo_soles.html). Precios, costos y montos.
    """

    template_name = "widgets/campo_soles.html"

    def __init__(self, attrs=None):
        super().__init__({"inputmode": "decimal", **(attrs or {})})


class Contador(forms.NumberInput):
    """
    Número entero con botones − / + (dic 2026): stock, stock mínimo y cantidades
    (cuentas/templates/widgets/contador.html). Se puede escribir igual; los botones los maneja
    static/js/numeros.js y respetan el mínimo y el máximo del campo.
    """

    template_name = "widgets/contador.html"

    def __init__(self, attrs=None):
        super().__init__({"inputmode": "numeric", **(attrs or {})})
