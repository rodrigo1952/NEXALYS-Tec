from django import forms
from django.core.exceptions import ValidationError

from . import destinos
from .models import MAX_CHIPS_ACTIVOS, Novedad


class NovedadForm(forms.ModelForm):
    """Publicar o editar una novedad (consola del administrador)."""

    destino = forms.ChoiceField(label="Lleva a…", required=False, choices=destinos.opciones)

    class Meta:
        model = Novedad
        fields = ["titulo", "texto", "publico", "tipo", "destino", "texto_boton", "chip_nuevo", "destacada"]
        widgets = {
            "titulo": forms.TextInput(attrs={"class": "form-control", "maxlength": 70, "data-contar": "70",
                                             "placeholder": "Quita todas tus ofertas vencidas de una vez"}),
            "texto": forms.Textarea(attrs={"class": "form-control", "rows": 2, "maxlength": 160, "data-contar": "160",
                                           "placeholder": "Una o dos frases: qué cambió y dónde encontrarlo."}),
            "publico": forms.RadioSelect(attrs={"class": "btn-check"}),
            "tipo": forms.RadioSelect(attrs={"class": "btn-check"}),
            "texto_boton": forms.TextInput(attrs={"class": "form-control", "maxlength": 40,
                                                  "placeholder": "Ver cómo funciona"}),
            "chip_nuevo": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "destacada": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
        }
        error_messages = {"titulo": {"required": "Escribe un título."}, "texto": {"required": "Escribe la explicación."}}

    def clean(self):
        datos = super().clean()
        clave, publico, tipo = datos.get("destino") or "", datos.get("publico"), datos.get("tipo")
        destino = destinos.obtener(clave)
        if destino is not None:
            excluyentes = {(destinos.TIENDAS, Novedad.Publico.CLIENTES), (destinos.CLIENTES, Novedad.Publico.TIENDAS)}
            if (destino.para, publico) in excluyentes:
                quien = "tiendas" if destino.para == destinos.TIENDAS else "clientes"
                self.add_error("destino", f"«{destino.nombre}» es solo para {quien}: con ese público nadie vería el botón.")
        if tipo == Novedad.Tipo.RETIRADO and destino is None:
            self.add_error("destino", "En «Retirado», elige en «Lleva a…» qué usar en su lugar.")
        if datos.get("chip_nuevo"):
            if destino is None:
                self.add_error("chip_nuevo", "Para mostrar el chip «Nuevo», elige en «Lleva a…» la sección nueva.")
            elif not destino.chip:
                self.add_error("chip_nuevo", f"«{destino.nombre}» no está en el menú: ahí no se puede mostrar el chip.")
            else:
                otras = [n for n in Novedad.objects.filter(chip_nuevo=True, retirada_el__isnull=True).exclude(pk=self.instance.pk)
                         if n.chip_vigente]
                if len(otras) >= MAX_CHIPS_ACTIVOS:
                    nombres = ", ".join(f"«{n.titulo}»" for n in otras)
                    self.add_error("chip_nuevo", f"Ya hay {MAX_CHIPS_ACTIVOS} chips «Nuevo» activos ({nombres}). "
                                                 "Espera a que venzan o quítale el chip a una.")
        if destino is None:
            datos["texto_boton"] = ""
        return datos

    def clean_destino(self):
        clave = self.cleaned_data.get("destino") or ""
        if clave and destinos.obtener(clave) is None:
            raise ValidationError("Elige una sección de la lista.")
        return clave
