// Lista desplegable con el diseño de NEXALYS (dic 2026), para <select data-lista-elegante>.
// - Solo en computadora (pantalla ancha y mouse). En el celular queda la lista propia del teléfono,
//   que es más cómoda con el dedo.
// - El <select> real sigue en la página (oculto) y es el que se envía: si este archivo falla,
//   la lista normal sigue funcionando.
// - Respeta los grupos (<optgroup>) y los ocultos (hidden), y avisa los cambios con el evento
//   «change» del select, así lo demás de la página reacciona igual que antes.
// - Listas de más de 8 opciones: buscador arriba (sin importar tildes ni mayúsculas).
// - Teclado: ↑ ↓ Inicio Fin para moverse, Enter para elegir, Esc para cerrar; en el buscador se escribe.
(function () {
  "use strict";
  if (!window.matchMedia || !window.matchMedia("(min-width: 768px) and (pointer: fine)").matches) return;

  var CON_BUSCADOR = 8;
  var contador = 0;

  function normalizar(texto) {
    return (texto || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  function mejorar(select) {
    if (select.dataset.listaEleganteLista) return;  // ya mejorada (si el archivo se carga dos veces)
    select.dataset.listaEleganteLista = "1";
    contador += 1;
    var id = "lista-elegante-" + contador;
    var totalOpciones = select.querySelectorAll("option").length;
    var caja = document.createElement("div");
    caja.className = "lista-elegante";
    var boton = document.createElement("button");
    boton.type = "button";
    boton.id = id + "-boton";
    boton.className = "form-select lista-elegante__boton" + (select.classList.contains("is-invalid") ? " is-invalid" : "");
    boton.setAttribute("aria-haspopup", "listbox");
    boton.setAttribute("aria-expanded", "false");
    var menu = document.createElement("div");
    menu.className = "lista-elegante__menu";
    menu.hidden = true;
    var buscador = null;
    if (totalOpciones > CON_BUSCADOR) {
      var cajaBuscar = document.createElement("div");
      cajaBuscar.className = "lista-elegante__buscar";
      cajaBuscar.innerHTML = '<i class="bi bi-search" aria-hidden="true"></i>';
      buscador = document.createElement("input");
      buscador.type = "search";
      buscador.className = "form-control form-control-sm";
      buscador.placeholder = "Buscar…";
      buscador.setAttribute("aria-label", "Buscar en la lista");
      buscador.setAttribute("autocomplete", "off");
      cajaBuscar.appendChild(buscador);
      menu.appendChild(cajaBuscar);
    }
    var lista = document.createElement("div");
    lista.className = "lista-elegante__opciones";
    lista.id = id + "-lista";
    lista.setAttribute("role", "listbox");
    lista.tabIndex = -1;
    menu.appendChild(lista);
    var vacio = document.createElement("div");
    vacio.className = "lista-elegante__vacio";
    vacio.textContent = "Sin resultados";
    vacio.hidden = true;
    menu.appendChild(vacio);
    boton.setAttribute("aria-controls", lista.id);

    select.parentNode.insertBefore(caja, select);
    caja.appendChild(boton);
    caja.appendChild(menu);
    caja.appendChild(select);
    select.classList.add("visually-hidden");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
    var etiqueta = select.id ? document.querySelector("label[for='" + select.id + "']") : null;
    if (etiqueta) {
      etiqueta.id = etiqueta.id || id + "-etiqueta";
      etiqueta.htmlFor = boton.id;
      lista.setAttribute("aria-labelledby", etiqueta.id);
    } else if (select.getAttribute("aria-label")) {
      boton.setAttribute("aria-label", select.getAttribute("aria-label") + ": " + (select.options[select.selectedIndex] || {}).text);
      lista.setAttribute("aria-label", select.getAttribute("aria-label"));
    }

    function textoElegido() {
      var opcion = select.options[select.selectedIndex];
      boton.textContent = opcion ? opcion.textContent : "";
      if (!etiqueta && select.getAttribute("aria-label")) {
        boton.setAttribute("aria-label", select.getAttribute("aria-label") + ": " + boton.textContent);
      }
    }

    function visibles() {
      return Array.prototype.filter.call(lista.querySelectorAll("[role=option]"), function (el) { return !el.hidden; });
    }

    function marcarActiva(elemento) {
      lista.querySelectorAll(".activa").forEach(function (el) { el.classList.remove("activa"); });
      if (!elemento) { lista.removeAttribute("aria-activedescendant"); return; }
      elemento.classList.add("activa");
      lista.setAttribute("aria-activedescendant", elemento.id);
      if (buscador) buscador.setAttribute("aria-activedescendant", elemento.id);
      elemento.scrollIntoView({ block: "nearest" });
    }

    function construir() {
      lista.innerHTML = "";
      var n = 0;
      function agregarOpcion(opcion, padre) {
        if (opcion.hidden || opcion.disabled) return;
        n += 1;
        var item = document.createElement("div");
        item.id = id + "-op-" + n;
        item.className = "lista-elegante__opcion";
        item.setAttribute("role", "option");
        item.dataset.valor = opcion.value;
        item.dataset.texto = normalizar(opcion.textContent);
        var elegida = opcion.value === select.value;
        item.setAttribute("aria-selected", elegida ? "true" : "false");
        if (elegida) item.classList.add("elegida");
        item.textContent = opcion.textContent;
        padre.appendChild(item);
      }
      function nuevoGrupo(titulo, clave) {
        var grupo = document.createElement("div");
        grupo.setAttribute("role", "group");
        if (titulo) {
          var t = document.createElement("div");
          t.className = "lista-elegante__grupo";
          t.id = id + "-" + clave + "-" + (n + 1);
          t.textContent = titulo;
          grupo.setAttribute("aria-labelledby", t.id);
          grupo.appendChild(t);
        }
        lista.appendChild(grupo);
        return grupo;
      }
      Array.prototype.forEach.call(select.children, function (hijo) {
        if (hijo.tagName === "OPTGROUP") {
          if (hijo.hidden || hijo.disabled) return;
          var grupo = nuevoGrupo(hijo.label, "g");
          Array.prototype.forEach.call(hijo.children, function (op) { agregarOpcion(op, grupo); });
        } else if (hijo.tagName === "OPTION") {
          // Opciones sueltas: título opcional con data-grupo-sueltas="…" en el select.
          agregarOpcion(hijo, nuevoGrupo(select.dataset.grupoSueltas || "", "s"));
        }
      });
    }

    function filtrar() {
      var texto = normalizar(buscador ? buscador.value.trim() : "");
      var hay = 0;
      lista.querySelectorAll("[role=group]").forEach(function (grupo) {
        var enGrupo = 0;
        grupo.querySelectorAll("[role=option]").forEach(function (item) {
          var mostrar = !texto || item.dataset.texto.indexOf(texto) !== -1;
          item.hidden = !mostrar;
          if (mostrar) enGrupo += 1;
        });
        grupo.hidden = enGrupo === 0;
        hay += enGrupo;
      });
      vacio.hidden = hay > 0;
      var actual = lista.querySelector(".activa");
      if (!actual || actual.hidden) marcarActiva(visibles()[0]);
    }

    function abrir() {
      construir();
      if (buscador) buscador.value = "";
      filtrar();
      menu.hidden = false;
      boton.setAttribute("aria-expanded", "true");
      caja.classList.add("abierta");
      marcarActiva(lista.querySelector(".elegida") || visibles()[0]);
      (buscador || lista).focus();
    }

    function cerrar(devolverFoco) {
      if (menu.hidden) return;
      menu.hidden = true;
      boton.setAttribute("aria-expanded", "false");
      caja.classList.remove("abierta");
      lista.removeAttribute("aria-activedescendant");
      if (devolverFoco) boton.focus();
    }

    function elegir(item) {
      if (!item) return;
      if (select.value !== item.dataset.valor) {
        select.value = item.dataset.valor;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      textoElegido();
      cerrar(true);
    }

    function teclas(e) {
      var items = visibles(), actual = lista.querySelector(".activa"), i = items.indexOf(actual);
      if (e.key === "ArrowDown") { e.preventDefault(); marcarActiva(items[Math.min(i + 1, items.length - 1)]); }
      else if (e.key === "ArrowUp") { e.preventDefault(); marcarActiva(items[Math.max(i - 1, 0)]); }
      else if (e.key === "Home" && e.target === lista) { e.preventDefault(); marcarActiva(items[0]); }
      else if (e.key === "End" && e.target === lista) { e.preventDefault(); marcarActiva(items[items.length - 1]); }
      else if (e.key === "Enter" || (e.key === " " && e.target === lista)) { e.preventDefault(); elegir(actual); }
      else if (e.key === "Escape") { e.preventDefault(); cerrar(true); }
      else if (e.key === "Tab") { cerrar(false); }
    }

    boton.addEventListener("click", function () { if (menu.hidden) abrir(); else cerrar(true); });
    boton.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); abrir(); }
    });
    lista.addEventListener("click", function (e) { elegir(e.target.closest("[role=option]")); });
    lista.addEventListener("mousemove", function (e) {
      var item = e.target.closest("[role=option]");
      if (item && !item.classList.contains("activa")) marcarActiva(item);
    });
    lista.addEventListener("keydown", teclas);
    if (buscador) {
      buscador.setAttribute("aria-controls", lista.id);
      buscador.addEventListener("input", filtrar);
      buscador.addEventListener("keydown", teclas);
    }
    document.addEventListener("click", function (e) { if (!caja.contains(e.target)) cerrar(false); });
    // Si otra parte de la página cambia el select (p. ej. «¿A quién?» lo devuelve a «Ninguna»), se actualiza el botón.
    if (select.form) select.form.addEventListener("change", textoElegido);
    select.addEventListener("change", textoElegido);
    textoElegido();
  }

  document.querySelectorAll("select[data-lista-elegante]").forEach(mejorar);
})();
