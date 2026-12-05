// Botones − / + de los números enteros (dic 2026): stock, stock mínimo, cantidad y conteo.
// El campo se puede escribir igual; los botones suman o restan de a uno (o el «step» del campo) sin pasar
// del mínimo ni del máximo, y avisan con «input» y «change» para que la página recalcule (subtotales, etc.).
// El HTML lo dibuja el servidor (cuentas/templates/widgets/contador.html o la plantilla del conteo), así que
// sirve también en las filas que se muestran después (ventas e ingresos). El botón queda gris en el límite.
(function () {
  "use strict";

  function numero(texto, porDefecto) {
    var n = parseFloat(texto);
    return isNaN(n) ? porDefecto : n;
  }

  function actualizar(caja) {
    var campo = caja.querySelector("input");
    if (!campo) return;
    var valor = numero(campo.value, null);
    var min = numero(campo.min, -Infinity), max = numero(campo.max, Infinity);
    var menos = caja.querySelector("[data-contador-paso='-1']"), mas = caja.querySelector("[data-contador-paso='1']");
    if (menos) menos.disabled = campo.disabled || campo.readOnly || (valor !== null ? valor <= min : !isFinite(min));
    if (mas) mas.disabled = campo.disabled || campo.readOnly || (valor !== null && valor >= max);
  }

  function actualizarTodas(raiz) {
    (raiz || document).querySelectorAll("[data-contador]").forEach(actualizar);
  }

  document.addEventListener("click", function (e) {
    var boton = e.target.closest("[data-contador-paso]");
    if (!boton) return;
    var caja = boton.closest("[data-contador]"), campo = caja && caja.querySelector("input");
    if (!campo || campo.disabled || campo.readOnly) return;
    var paso = numero(campo.step, 1) || 1, sentido = parseInt(boton.dataset.contadorPaso, 10);
    var min = numero(campo.min, -Infinity), max = numero(campo.max, Infinity);
    var valor = numero(campo.value, null), nuevo;
    if (valor === null) nuevo = sentido > 0 ? Math.max(isFinite(min) ? min : 0, paso) : (isFinite(min) ? min : 0);
    else nuevo = valor + sentido * paso;
    nuevo = Math.min(max, Math.max(min, nuevo));
    var decimales = (String(paso).split(".")[1] || "").length;
    var texto = nuevo.toFixed(decimales);
    if (texto !== campo.value) {
      campo.value = texto;
      campo.dispatchEvent(new Event("input", { bubbles: true }));
      campo.dispatchEvent(new Event("change", { bubbles: true }));
    }
    actualizar(caja);
  });

  // El máximo puede cambiar (en una venta, el stock del producto elegido) y los borradores se recuperan después.
  ["input", "change"].forEach(function (tipo) {
    document.addEventListener(tipo, function (e) {
      var form = e.target.form || e.target.closest && e.target.closest("form");
      actualizarTodas(form || document);
    });
  });
  document.addEventListener("borrador:restaurado", function () { actualizarTodas(); }, true);
  actualizarTodas();
})();
