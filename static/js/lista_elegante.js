// Lista desplegable con el diseño de NEXALYS (dic 2026), para <select data-lista-elegante>.
// - Solo en computadora (pantalla ancha y mouse). En el celular queda la lista propia del teléfono,
//   que es más cómoda con el dedo.
// - El <select> real sigue en la página (oculto) y es el que se envía: si este archivo falla,
//   la lista normal sigue funcionando.
// - Respeta los grupos (<optgroup>) y los que estén ocultos (hidden), y avisa los cambios con el
//   evento «change» del select, así lo demás de la página reacciona igual que antes.
// - Teclado: ↑ ↓ Inicio Fin para moverse, Enter o Espacio para elegir, Esc para cerrar.
(function () {
  "use strict";
  if (!window.matchMedia || !window.matchMedia("(min-width: 768px) and (pointer: fine)").matches) return;

  var contador = 0;

  document.querySelectorAll("select[data-lista-elegante]").forEach(function (select) {
    contador += 1;
    var id = "lista-elegante-" + contador;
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
    menu.id = id + "-menu";
    menu.setAttribute("role", "listbox");
    menu.tabIndex = -1;
    menu.hidden = true;
    boton.setAttribute("aria-controls", menu.id);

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
      menu.setAttribute("aria-labelledby", etiqueta.id);
    }

    function textoElegido() {
      var opcion = select.options[select.selectedIndex];
      boton.textContent = opcion ? opcion.textContent : "";
    }

    function opcionesVisibles() {
      return Array.prototype.slice.call(menu.querySelectorAll("[role=option]"));
    }

    function marcarActiva(elemento) {
      menu.querySelectorAll(".activa").forEach(function (el) { el.classList.remove("activa"); });
      if (!elemento) return;
      elemento.classList.add("activa");
      menu.setAttribute("aria-activedescendant", elemento.id);
      elemento.scrollIntoView({ block: "nearest" });
    }

    function construir() {
      menu.innerHTML = "";
      var n = 0;
      function agregarOpcion(opcion, padre) {
        if (opcion.hidden || opcion.disabled) return;
        n += 1;
        var item = document.createElement("div");
        item.id = id + "-op-" + n;
        item.className = "lista-elegante__opcion";
        item.setAttribute("role", "option");
        item.dataset.valor = opcion.value;
        var elegida = opcion.value === select.value;
        item.setAttribute("aria-selected", elegida ? "true" : "false");
        if (elegida) item.classList.add("elegida");
        item.textContent = opcion.textContent;
        padre.appendChild(item);
      }
      Array.prototype.forEach.call(select.children, function (hijo) {
        if (hijo.tagName === "OPTGROUP") {
          if (hijo.hidden || hijo.disabled) return;
          var grupo = document.createElement("div");
          grupo.setAttribute("role", "group");
          var titulo = document.createElement("div");
          titulo.className = "lista-elegante__grupo";
          titulo.id = id + "-g-" + (n + 1);
          titulo.textContent = hijo.label;
          grupo.setAttribute("aria-labelledby", titulo.id);
          grupo.appendChild(titulo);
          Array.prototype.forEach.call(hijo.children, function (op) { agregarOpcion(op, grupo); });
          menu.appendChild(grupo);
        } else if (hijo.tagName === "OPTION") {
          // Opciones sueltas (fuera de un grupo): título opcional con data-grupo-sueltas="…" en el select.
          var suelto = document.createElement("div");
          suelto.setAttribute("role", "group");
          if (select.dataset.grupoSueltas) {
            var tituloSuelto = document.createElement("div");
            tituloSuelto.className = "lista-elegante__grupo";
            tituloSuelto.id = id + "-s-" + (n + 1);
            tituloSuelto.textContent = select.dataset.grupoSueltas;
            suelto.setAttribute("aria-labelledby", tituloSuelto.id);
            suelto.appendChild(tituloSuelto);
          }
          agregarOpcion(hijo, suelto);
          menu.appendChild(suelto);
        }
      });
    }

    function abrir() {
      construir();
      menu.hidden = false;
      boton.setAttribute("aria-expanded", "true");
      caja.classList.add("abierta");
      marcarActiva(menu.querySelector(".elegida") || menu.querySelector("[role=option]"));
      menu.focus();
    }

    function cerrar(devolverFoco) {
      if (menu.hidden) return;
      menu.hidden = true;
      boton.setAttribute("aria-expanded", "false");
      caja.classList.remove("abierta");
      menu.removeAttribute("aria-activedescendant");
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

    boton.addEventListener("click", function () { if (menu.hidden) abrir(); else cerrar(true); });
    boton.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); abrir(); }
    });
    menu.addEventListener("click", function (e) { elegir(e.target.closest("[role=option]")); });
    menu.addEventListener("mousemove", function (e) {
      var item = e.target.closest("[role=option]");
      if (item && !item.classList.contains("activa")) marcarActiva(item);
    });
    menu.addEventListener("keydown", function (e) {
      var items = opcionesVisibles(), actual = menu.querySelector(".activa"), i = items.indexOf(actual);
      if (e.key === "ArrowDown") { e.preventDefault(); marcarActiva(items[Math.min(i + 1, items.length - 1)]); }
      else if (e.key === "ArrowUp") { e.preventDefault(); marcarActiva(items[Math.max(i - 1, 0)]); }
      else if (e.key === "Home") { e.preventDefault(); marcarActiva(items[0]); }
      else if (e.key === "End") { e.preventDefault(); marcarActiva(items[items.length - 1]); }
      else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); elegir(actual); }
      else if (e.key === "Escape") { e.preventDefault(); cerrar(true); }
      else if (e.key === "Tab") { cerrar(false); }
    });
    document.addEventListener("click", function (e) { if (!caja.contains(e.target)) cerrar(false); });
    // Si otra parte de la página cambia el select (p. ej. «¿A quién?» lo devuelve a «Ninguna»), se actualiza el botón.
    if (select.form) select.form.addEventListener("change", textoElegido);
    select.addEventListener("change", textoElegido);
    textoElegido();
  });
})();
