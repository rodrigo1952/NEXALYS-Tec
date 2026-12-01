// Consola · Publicar novedad (dic 2026): contadores de letras y vista previa en vivo de cómo
// se verá en la campanita y en el menú. El servidor vuelve a revisar todo al guardar.
(function () {
  "use strict";
  var form = document.querySelector("[data-form-novedad]");
  if (!form) return;
  var vista = document.querySelector("[data-vista-novedad]");
  var porDefecto = JSON.parse(document.getElementById("botones-por-defecto").textContent);
  var ETIQUETAS = { nuevo: "Nuevo", mejora: "Mejora", arreglo: "Arreglo", proximo: "Próximo cambio", retirado: "Retirado" };
  var ICONOS = { nuevo: "stars", mejora: "arrow-up-circle", arreglo: "wrench-adjustable", proximo: "calendar-event", retirado: "archive" };
  var PUBLICO = { todos: "todos", tiendas: "las tiendas", clientes: "los clientes" };

  function valor(nombre) {
    var campo = form.querySelector("[name=" + nombre + "]:checked") || form.querySelector("[name=" + nombre + "]");
    if (!campo) return "";
    if (campo.type === "checkbox") return campo.checked;
    return campo.value;
  }

  function contar(campo) {
    var salida = form.querySelector("[data-contador-de=" + campo.name + "]");
    if (salida) salida.textContent = campo.value.length + " / " + campo.dataset.contar;
  }

  function actualizar() {
    var tipo = valor("tipo") || "nuevo";
    var destino = form.querySelector("[name=destino]");
    var opcion = destino.options[destino.selectedIndex];
    var boton = valor("texto_boton").trim() || porDefecto[destino.value] || "";
    vista.querySelector("[data-v-titulo]").textContent = valor("titulo").trim() || "Título de la novedad";
    vista.querySelector("[data-v-texto]").textContent = valor("texto").trim() || "Explicación corta.";
    var etiqueta = vista.querySelector("[data-v-tipo]");
    etiqueta.textContent = ETIQUETAS[tipo];
    etiqueta.className = "tipo tipo--" + tipo;
    vista.querySelector("[data-v-icono]").className = "bi bi-" + ICONOS[tipo];
    var enlace = vista.querySelector("[data-v-boton]");
    enlace.textContent = boton ? boton + " →" : "";
    enlace.parentElement.querySelector("[data-v-separador]").classList.toggle("d-none", !boton);
    form.querySelector("[name=texto_boton]").placeholder = porDefecto[destino.value] || "Elige antes «Lleva a…»";
    document.querySelector("[data-v-publico]").textContent = PUBLICO[valor("publico")] || "todos";
    var chip = document.querySelector("[data-v-chip]");
    chip.classList.toggle("d-none", !(valor("chip_nuevo") && destino.value));
    chip.querySelector("[data-v-chip-nombre]").textContent = opcion ? opcion.dataset.menu || opcion.textContent : "";
    document.querySelector("[data-v-ventanita]").classList.toggle("d-none", !valor("destacada"));
  }

  form.querySelectorAll("[data-contar]").forEach(function (campo) {
    contar(campo);
    campo.addEventListener("input", function () { contar(campo); });
  });
  form.addEventListener("input", actualizar);
  form.addEventListener("change", actualizar);
  actualizar();
})();
