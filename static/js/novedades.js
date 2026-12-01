// Bandeja de Novedades (dic 2026): campanita de la cabecera, pestañas, ventanita «¿Qué hay de nuevo?»
// y el aviso «Deshacer». Va en un archivo aparte (no en atributos «on…») por la cabecera CSP.
(function () {
  "use strict";

  // Al abrir la campanita, lo que había sin leer se marca como leído (el número rojo desaparece).
  document.querySelectorAll("[data-campanita]").forEach(function (campanita) {
    campanita.addEventListener("shown.bs.dropdown", function () {
      var contador = campanita.querySelector("[data-contador-novedades]");
      var form = campanita.parentElement.querySelector("form[data-marcar-leidas]");
      if (!contador || !form || !window.fetch) return;
      fetch(form.action, {
        method: "POST", body: new FormData(form), credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" }
      }).then(function (respuesta) {
        if (!respuesta.ok) return;
        document.querySelectorAll("[data-contador-novedades], [data-punto-novedades]").forEach(function (el) { el.remove(); });
        campanita.setAttribute("aria-label", "Novedades");
      }).catch(function () {});
    });
  });

  // Pestañas «Todas / De la página / De mi tienda» dentro de la campanita (sin recargar).
  document.addEventListener("click", function (evento) {
    var pestana = evento.target.closest("[data-filtro]");
    if (!pestana) return;
    var bandeja = pestana.closest(".bandeja");
    var filtro = pestana.dataset.filtro, visibles = 0;
    bandeja.querySelectorAll("[data-filtro]").forEach(function (b) {
      var activa = b === pestana;
      b.classList.toggle("activa", activa);
      b.setAttribute("aria-pressed", activa ? "true" : "false");
    });
    bandeja.querySelectorAll(".aviso[data-origen]").forEach(function (aviso) {
      var mostrar = filtro === "todas" || aviso.dataset.origen === filtro;
      aviso.classList.toggle("d-none", !mostrar);
      if (mostrar) visibles++;
    });
    var vacia = bandeja.querySelector("[data-sin-resultados]");
    if (vacia) vacia.classList.toggle("d-none", visibles > 0);
  });

  // Ventanita «¿Qué hay de nuevo?»: se abre sola al cargar (el servidor ya decidió que toca mostrarla).
  var ventanita = document.querySelector("[data-abrir-al-cargar]");
  if (ventanita && window.bootstrap) {
    bootstrap.Modal.getOrCreateInstance(ventanita).show();
  }

  // El aviso «Deshacer» se va solo a los 10 segundos.
  document.querySelectorAll("[data-autocierre-toast]").forEach(function (aviso) {
    setTimeout(function () {
      if (window.bootstrap) bootstrap.Toast.getOrCreateInstance(aviso).hide();
      else aviso.classList.remove("show");
    }, 10000);
  });
})();
