// Calendario con el diseño de NEXALYS (dic 2026), para <input type="date" data-calendario="…">.
// - Solo en computadora (pantalla ancha y mouse). En el celular queda el calendario propio del teléfono.
// - El <input type="date"> real sigue en la página (oculto) y es el que se envía: si este archivo falla,
//   el campo normal sigue funcionando. Los cambios se avisan con los eventos «input» y «change».
// - En español, la semana empieza el lunes. Respeta min y max del campo (los días fuera quedan en gris).
// - data-calendario:
//     "oferta"         atajos «En 1 semana», «Fin de mes» y «Sin fecha límite» (vacío = sin fecha límite).
//     "compra"         atajos «Hoy», «Ayer» y «Borrar».
//     "desde"/"hasta"  un rango (Resumen): data-calendario-par="id del otro campo"; pinta los días del rango
//                      y trae periodos rápidos (Hoy, Últimos 7 días, Este mes, Mes pasado, Este año) que llenan
//                      los dos campos y muestran el resumen.
// - Teclado: flechas día a día, Inicio/Fin de la semana, RePág/AvPág mes a mes, Enter para elegir, Esc para cerrar.
(function () {
  "use strict";
  if (!window.matchMedia || !window.matchMedia("(min-width: 768px) and (pointer: fine)").matches) return;

  var MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
    "octubre", "noviembre", "diciembre"];
  var DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"];
  var contador = 0;

  function dos(n) { return (n < 10 ? "0" : "") + n; }
  function aTexto(f) { return f.getFullYear() + "-" + dos(f.getMonth() + 1) + "-" + dos(f.getDate()); }
  function leer(texto) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(texto || "");
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }
  function hoy() { var d = new Date(); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
  function sumarDias(f, n) { return new Date(f.getFullYear(), f.getMonth(), f.getDate() + n); }
  function finDeMes(f) { return new Date(f.getFullYear(), f.getMonth() + 1, 0); }
  function mismoDia(a, b) { return !!a && !!b && a.getTime() === b.getTime(); }
  function mayusc(t) { return t.charAt(0).toUpperCase() + t.slice(1); }
  function legible(f) { return f.getDate() + " de " + MESES[f.getMonth()] + " de " + f.getFullYear(); }

  function mejorar(input) {
    if (input.dataset.calendarioListo) return;
    input.dataset.calendarioListo = "1";
    contador += 1;
    var id = "calendario-" + contador;
    var tipo = input.dataset.calendario || "";
    var par = input.dataset.calendarioPar ? document.getElementById(input.dataset.calendarioPar) : null;
    var esRango = (tipo === "desde" || tipo === "hasta") && !!par;
    var vacioTexto = tipo === "oferta" ? "Sin fecha límite" : "dd/mm/aaaa";

    var caja = document.createElement("div");
    caja.className = "calendario" + (input.style.width === "auto" ? " calendario--corto" : "");
    var boton = document.createElement("button");
    boton.type = "button";
    boton.id = id + "-boton";
    boton.className = "form-control campo-fecha" + (input.classList.contains("form-control-sm") ? " form-control-sm" : "") +
      (input.classList.contains("is-invalid") ? " is-invalid" : "");
    boton.setAttribute("aria-haspopup", "dialog");
    boton.setAttribute("aria-expanded", "false");
    boton.innerHTML = '<span class="campo-fecha__texto"></span><i class="bi bi-calendar3" aria-hidden="true"></i>';
    var textoBoton = boton.firstChild;

    var panel = document.createElement("div");
    panel.className = "cal" + (esRango ? " cal--rango" : "");
    panel.id = id + "-panel";
    panel.setAttribute("role", "dialog");
    panel.hidden = true;
    boton.setAttribute("aria-controls", panel.id);

    input.parentNode.insertBefore(caja, input);
    caja.appendChild(boton);
    caja.appendChild(panel);
    caja.appendChild(input);
    input.classList.add("visually-hidden");
    input.tabIndex = -1;
    input.setAttribute("aria-hidden", "true");
    var etiqueta = input.id ? document.querySelector("label[for='" + input.id + "']") : null;
    var nombreCampo = etiqueta ? etiqueta.textContent.trim() : (input.getAttribute("aria-label") || "Fecha");
    if (etiqueta) etiqueta.htmlFor = boton.id;
    panel.setAttribute("aria-label", "Elegir fecha: " + nombreCampo);

    var mesVisto = null;   // primer día del mes que se muestra
    var enfocado = null;   // día con el foco del teclado

    function limites() {
      var min = leer(input.min), max = leer(input.max);
      if (esRango && tipo === "hasta") { var d = leer(par.value); if (d && (!min || d > min)) min = d; }
      if (esRango && tipo === "desde") { var h = leer(par.value); if (h && (!max || h < max)) max = h; }
      return { min: min, max: max };
    }
    function permitido(f) {
      var l = limites();
      return !(l.min && f < l.min) && !(l.max && f > l.max);
    }

    function textoElegido() {
      var f = leer(input.value);
      textoBoton.textContent = f ? dos(f.getDate()) + "/" + dos(f.getMonth() + 1) + "/" + f.getFullYear() : vacioTexto;
      boton.classList.toggle("campo-fecha--vacio", !f);
      boton.setAttribute("aria-label", nombreCampo + ": " + (f ? legible(f) : (tipo === "oferta" ? vacioTexto : "sin fecha")));
    }

    function poner(valor) {
      if (input.value !== valor) {
        input.value = valor;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }
      textoElegido();
    }

    function boton_(clase, texto, alHacer) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = clase;
      b.textContent = texto;
      b.addEventListener("click", alHacer);
      return b;
    }

    function dibujar() {
      panel.innerHTML = "";
      var elegido = leer(input.value), otro = esRango ? leer(par.value) : null;
      var inicio = tipo === "desde" ? elegido : otro, fin = tipo === "desde" ? otro : elegido;

      if (esRango) {
        var presets = document.createElement("div");
        presets.className = "cal__presets";
        var h = hoy();
        [
          ["Hoy", h, h],
          ["Últimos 7 días", sumarDias(h, -6), h],
          ["Este mes", new Date(h.getFullYear(), h.getMonth(), 1), h],
          ["Mes pasado", new Date(h.getFullYear(), h.getMonth() - 1, 1), new Date(h.getFullYear(), h.getMonth(), 0)],
          ["Este año", new Date(h.getFullYear(), 0, 1), h],
        ].forEach(function (p) {
          var activo = mismoDia(inicio, p[1]) && mismoDia(fin, p[2]);
          var b = boton_("cal__preset" + (activo ? " activo" : ""), p[0], function () {
            var desde = tipo === "desde" ? input : par, hasta = tipo === "desde" ? par : input;
            desde.value = aTexto(p[1]);
            hasta.value = aTexto(p[2]);
            [desde, hasta].forEach(function (c) {
              c.dispatchEvent(new Event("input", { bubbles: true }));
              c.dispatchEvent(new Event("change", { bubbles: true }));
            });
            cerrar(true);
            if (input.form) { if (input.form.requestSubmit) input.form.requestSubmit(); else input.form.submit(); }
          });
          if (activo) b.setAttribute("aria-pressed", "true");
          presets.appendChild(b);
        });
        panel.appendChild(presets);
      }

      var zona = document.createElement("div");
      zona.className = "cal__mes";
      var cabecera = document.createElement("div");
      cabecera.className = "cal__cabecera";
      var antes = boton_("cal__flecha", "", function () { moverMes(-1); panel.querySelectorAll(".cal__flecha")[0].focus(); });
      antes.innerHTML = '<i class="bi bi-chevron-left" aria-hidden="true"></i>';
      antes.setAttribute("aria-label", "Mes anterior");
      var despues = boton_("cal__flecha", "", function () { moverMes(1); panel.querySelectorAll(".cal__flecha")[1].focus(); });
      despues.innerHTML = '<i class="bi bi-chevron-right" aria-hidden="true"></i>';
      despues.setAttribute("aria-label", "Mes siguiente");
      var titulo = document.createElement("strong");
      titulo.className = "cal__titulo";
      titulo.setAttribute("aria-live", "polite");
      titulo.textContent = mayusc(MESES[mesVisto.getMonth()]) + " " + mesVisto.getFullYear();
      cabecera.appendChild(antes);
      cabecera.appendChild(titulo);
      cabecera.appendChild(despues);
      zona.appendChild(cabecera);

      var semana = document.createElement("div");
      semana.className = "cal__semana";
      semana.setAttribute("aria-hidden", "true");
      DIAS.forEach(function (d) { var s = document.createElement("span"); s.textContent = d; semana.appendChild(s); });
      zona.appendChild(semana);

      var dias = document.createElement("div");
      dias.className = "cal__dias";
      var vacios = (mesVisto.getDay() + 6) % 7;  // lunes = 0
      for (var v = 0; v < vacios; v++) { var e = document.createElement("span"); e.className = "cal__vacio"; dias.appendChild(e); }
      var ultimo = finDeMes(mesVisto).getDate(), h2 = hoy();
      for (var n = 1; n <= ultimo; n++) {
        var f = new Date(mesVisto.getFullYear(), mesVisto.getMonth(), n);
        var dia = document.createElement("button");
        dia.type = "button";
        dia.className = "cal__dia";
        dia.textContent = n;
        dia.dataset.fecha = aTexto(f);
        dia.tabIndex = mismoDia(f, enfocado) ? 0 : -1;
        var etiquetaDia = legible(f);
        if (mismoDia(f, h2)) { dia.classList.add("cal__dia--hoy"); dia.setAttribute("aria-current", "date"); etiquetaDia += ", hoy"; }
        if (mismoDia(f, elegido)) { dia.classList.add("cal__dia--elegido"); dia.setAttribute("aria-pressed", "true"); }
        if (esRango && inicio && fin && f >= inicio && f <= fin) {
          dia.classList.add("cal__dia--en-rango");
          if (mismoDia(f, inicio)) dia.classList.add("cal__dia--inicio");
          if (mismoDia(f, fin)) dia.classList.add("cal__dia--fin");
          if (!mismoDia(f, elegido) && (mismoDia(f, inicio) || mismoDia(f, fin))) dia.classList.add("cal__dia--borde");
        }
        if (!permitido(f)) { dia.classList.add("cal__dia--bloqueado"); dia.setAttribute("aria-disabled", "true"); etiquetaDia += ", no disponible"; }
        dia.setAttribute("aria-label", etiquetaDia);
        dias.appendChild(dia);
      }
      zona.appendChild(dias);

      var atajos = [];
      if (tipo === "oferta") {
        atajos = [["En 1 semana", function () { return sumarDias(hoy(), 7); }], ["Fin de mes", function () { return finDeMes(hoy()); }],
          ["Sin fecha límite", null]];
      } else if (tipo === "compra") {
        atajos = [["Hoy", hoy], ["Ayer", function () { return sumarDias(hoy(), -1); }], ["Borrar", null]];
      }
      if (atajos.length) {
        var fila = document.createElement("div");
        fila.className = "cal__atajos";
        atajos.forEach(function (a) {
          var fecha = a[1] ? a[1]() : null;
          if (fecha && !permitido(fecha)) return;
          if (!a[1] && input.required) return;
          fila.appendChild(boton_("cal__atajo" + (a[1] ? "" : " cal__atajo--quitar"), a[0], function () {
            poner(fecha ? aTexto(fecha) : "");
            cerrar(true);
          }));
        });
        zona.appendChild(fila);
      }
      panel.appendChild(zona);
    }

    function enfocarDia() {
      var d = panel.querySelector(".cal__dia[data-fecha='" + aTexto(enfocado) + "']");
      if (d) d.focus();
    }

    function irA(fecha, conFoco) {
      enfocado = fecha;
      if (fecha.getMonth() !== mesVisto.getMonth() || fecha.getFullYear() !== mesVisto.getFullYear()) {
        mesVisto = new Date(fecha.getFullYear(), fecha.getMonth(), 1);
      }
      dibujar();
      if (conFoco) enfocarDia();
    }

    function moverMes(paso) {
      var objetivo = new Date(mesVisto.getFullYear(), mesVisto.getMonth() + paso, 1);
      var dia = Math.min(enfocado.getDate(), finDeMes(objetivo).getDate());
      enfocado = new Date(objetivo.getFullYear(), objetivo.getMonth(), dia);
      mesVisto = objetivo;
      dibujar();
    }

    function abrir() {
      var elegido = leer(input.value), l = limites(), base = elegido || hoy();
      if (!elegido && l.min && base < l.min) base = l.min;
      if (!elegido && l.max && base > l.max) base = l.max;
      enfocado = base;
      mesVisto = new Date(base.getFullYear(), base.getMonth(), 1);
      dibujar();
      panel.hidden = false;
      panel.classList.remove("cal--derecha");
      if (panel.getBoundingClientRect().right > document.documentElement.clientWidth - 8) panel.classList.add("cal--derecha");
      boton.setAttribute("aria-expanded", "true");
      boton.classList.add("campo-fecha--abierto");
      enfocarDia();
    }

    function cerrar(devolverFoco) {
      if (panel.hidden) return;
      panel.hidden = true;
      boton.setAttribute("aria-expanded", "false");
      boton.classList.remove("campo-fecha--abierto");
      if (devolverFoco) boton.focus();
    }

    boton.addEventListener("click", function () { if (panel.hidden) abrir(); else cerrar(true); });
    boton.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" && panel.hidden) { e.preventDefault(); abrir(); }
    });
    panel.addEventListener("click", function (e) {
      var dia = e.target.closest(".cal__dia");
      if (!dia || dia.getAttribute("aria-disabled") === "true") return;
      poner(dia.dataset.fecha);
      cerrar(true);
    });
    panel.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { e.preventDefault(); cerrar(true); return; }
      if (!e.target.classList.contains("cal__dia")) return;
      var pasos = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
      var dSemana = (enfocado.getDay() + 6) % 7;
      if (pasos[e.key]) { e.preventDefault(); irA(sumarDias(enfocado, pasos[e.key]), true); }
      else if (e.key === "Home") { e.preventDefault(); irA(sumarDias(enfocado, -dSemana), true); }
      else if (e.key === "End") { e.preventDefault(); irA(sumarDias(enfocado, 6 - dSemana), true); }
      else if (e.key === "PageUp" || e.key === "PageDown") { e.preventDefault(); moverMes(e.key === "PageUp" ? -1 : 1); enfocarDia(); }
    });
    caja.addEventListener("focusout", function (e) {
      if (e.relatedTarget && !caja.contains(e.relatedTarget)) cerrar(false);
    });
    // composedPath: al cambiar de mes el panel se vuelve a dibujar y el botón tocado ya no está en la página.
    document.addEventListener("click", function (e) {
      var ruta = e.composedPath ? e.composedPath() : [e.target];
      if (ruta.indexOf(caja) === -1) cerrar(false);
    });
    // Si otra parte de la página cambia la fecha (borrador recuperado, el otro campo del rango), se actualiza el texto.
    if (input.form) {
      input.form.addEventListener("change", textoElegido);
      input.form.addEventListener("borrador:restaurado", textoElegido);
      input.form.addEventListener("reset", function () { setTimeout(textoElegido); });
    }
    textoElegido();
  }

  document.querySelectorAll("input[type=date][data-calendario]").forEach(mejorar);
})();
