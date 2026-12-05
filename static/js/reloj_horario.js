// Reloj del horario del local (dic 2026): cada minuto vuelve a pedir el reloj al servidor
// (tiendas:horario_reloj, con la hora de Perú) y lo reemplaza. Así avanzan la cuenta regresiva y el
// punto «Ahora», y cambia el estado (abierto, cierra pronto, refrigerio, cerrado) sin recargar la página.
// Con la pestaña escondida no pide nada; al volver a la pestaña se actualiza enseguida.
(function () {
  "use strict";
  var caja = document.querySelector("[data-reloj-horario]");
  if (!caja || !window.fetch) return;

  function actualizar() {
    if (document.hidden || !caja) return;
    fetch(caja.dataset.relojHorario, { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.text() : null; })
      .then(function (html) {
        if (!html) return;
        var plantilla = document.createElement("template");
        plantilla.innerHTML = html.trim();
        var nueva = plantilla.content.firstElementChild;
        if (nueva && nueva.hasAttribute("data-reloj-horario")) {
          caja.replaceWith(nueva);
          caja = nueva;
        }
      })
      .catch(function () { /* sin conexión: se intenta otra vez el próximo minuto */ });
  }

  function programar() {
    // Justo después del cambio de minuto.
    setTimeout(function () { actualizar(); programar(); }, 60000 - (Date.now() % 60000) + 800);
  }

  programar();
  document.addEventListener("visibilitychange", function () { if (!document.hidden) actualizar(); });
})();
