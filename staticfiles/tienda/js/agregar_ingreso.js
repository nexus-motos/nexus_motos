  $(document).ready(function() {
    //forma 1
    var tablaPrd = $('#tablaProductosDT').DataTable({
      paging: false,
      scrollY: '50vh',
      scrollCollapse: true,
      fixedHeader: true,
      autoWidth: false,
      language: {
        info: "Mostrando _TOTAL_ productos",
        infoEmpty: "No hay productos disponibles",
        zeroRecords: "No se encontraron productos",
        emptyTable: "No hay productos en la tabla",
      },
      order: [[1, 'asc'], ]
    });

    // Al abrir el modal, reajusta columnas
    $('#modalProductos').on('shown.bs.modal', function () {
      setTimeout(function () {
        tablaPrd.columns.adjust().draw();
      }, 100);
    });


    // forma 02
    /*let tablaPrd = null;

    $('#modalProductos').on('shown.bs.modal', function () {
      if (!tablaPrd) {
        tablaPrd = $('#tablaProductosDT').DataTable({
          paging: false,
          scrollY: '50vh',
          scrollCollapse: true,
          fixedHeader: true,
          autoWidth: false,
          language: {
            search: "Buscar:",
            info: "Mostrando _TOTAL_ productos",
            infoEmpty: "No hay productos disponibles",
            zeroRecords: "No se encontraron productos",
            emptyTable: "No hay productos en la tabla",
          }
        });
      } else {
        tablaPrd.columns.adjust().draw();
      }
    }); */

  });
  
  const numDocInput = document.querySelector('#entrada_num_doc');
  const comentNumDoc = document.createElement('div');
  comentNumDoc.classList.add('text-danger', 'small');
  numDocInput.parentNode.appendChild(comentNumDoc);
  const overlay = document.getElementById('loadingOverlay');

  // Un mismo N° de documento puede repetirse entre proveedores o tipos: se compara por proveedor + tipo + N°.
  // Se revisa al salir del campo y al cambiar el proveedor o el tipo; el valor digitado se conserva.
  const proveedorSelect = document.getElementById('proveedor');
  const tipoDocSelect = document.getElementById('tipo_doc');
  let documentoDuplicado = false;

  function verificarNumDoc() {
    const numDoc = numDocInput.value.trim();
    documentoDuplicado = false;
    comentNumDoc.textContent = "";
    numDocInput.classList.remove('is-invalid');
    if (!numDoc || !proveedorSelect.value || !tipoDocSelect.value) return;

    const params = new URLSearchParams({ num_doc: numDoc, proveedor_id: proveedorSelect.value, tipo_doc: tipoDocSelect.value });
    overlay.style.display = 'flex';

    fetch(`?${params}`)
      .then(response => response.json())
      .then(data => {
        if (data.existeNumDoc) {
          documentoDuplicado = true;
          comentNumDoc.textContent = `Este proveedor ya tiene registrado el documento "${numDoc}" (compra N° ${data.compra_id}).`;
          numDocInput.classList.add('is-invalid');
        }
      })
      .catch(error => {
          console.error("Error al verificar N° Doc.:", error);
          comentNumDoc.textContent = `Ocurrió un error al verificar el N° Doc. "${numDoc}".`;
          numDocInput.classList.add('is-invalid');
      })
      .finally(() => {
          overlay.style.display = 'none';
      });
  }

  numDocInput.addEventListener('blur', verificarNumDoc);
  proveedorSelect.addEventListener('change', verificarNumDoc);
  tipoDocSelect.addEventListener('change', verificarNumDoc);
  
  
  let articulosSeleccionados = {};

  // Variantes activas de cada producto: { idProducto: [{id, color, talla, codigo}] }
  const VARIANTES = JSON.parse((document.getElementById('variantes-data') || { textContent: '{}' }).textContent);

  // Gastos adicionales (sin IGV) del último ingreso de cada producto y umbral de la alerta (el mismo del servidor)
  const REF = JSON.parse((document.getElementById('ref-costos-data') || { textContent: '{}' }).textContent);
  const REF_PROD = REF.productos || {};
  const nombresProd = {};  // id -> "TIPO MARCA MODELO" para los mensajes

  // Aviso con SweetAlert2 (igual que el resto del sistema) en lugar del alert() nativo del navegador.
  // `detalles`: lista opcional de viñetas bajo el mensaje.
  function avisar(mensaje, detalles) {
    const lista = detalles && detalles.length
      ? `<ul class="text-start mt-2 mb-0">${detalles.map(d => `<li>${d}</li>`).join('')}</ul>`
      : '';
    Swal.fire({
      icon: 'warning',
      title: 'Revisa los datos',
      html: `<div>${mensaje}</div>${lista}`,
      confirmButtonText: 'Aceptar',
      customClass: { popup: 'mi-popup-sw', container: 'mi-container-sw' }
    });
  }

  function agregarArticulo(id, codigo, marca, modelo, grupo, tipo) {
    if (articulosSeleccionados[id]) return;

    // Modo de la línea:
    //  'moto'      -> por unidad N° chasis (VIN) + N° motor + color (toda moto lleva color)
    //  'variantes' -> accesorio con color/talla: la cantidad se reparte entre sus variantes (sin series)
    //  'cantidad'  -> accesorio sin variantes: solo cantidad (sin series)
    const variantes = VARIANTES[id] || [];
    const esMoto = grupo === 'MOTOCICLETA';
    if (esMoto && variantes.length === 0) {
      avisar('Esta motocicleta no tiene colores definidos. Agrégalos en Productos > Editar y vuelve a intentarlo.');
      return;
    }
    const modo = esMoto ? 'moto' : (variantes.length ? 'variantes' : 'cantidad');

    articulosSeleccionados[id] = { cantidad: modo === 'variantes' ? 0 : 1, precio: 0, subtotal: 0, servLog: 0, tasa: 0, acond: 0 };
    nombresProd[id] = [tipo, marca, modelo].join(' ');
    // Gastos adicionales por unidad: las motos llevan los tres; los accesorios solo "Servicios logísticos".
    // Las filas de tasas y acondicionamiento se ocultan (siguen en 0, así los cálculos y el envío no cambian).
    const gastosSoloMoto = esMoto ? '' : ' style="display:none"';
    // Con variantes, la cantidad de cada color/talla se escribe en la propia celda "Cantidad"; el total va en un campo oculto
    const celdaCantidad = modo === 'variantes'
      ? `<input type="hidden" class="cantidad" value="0" id="cant_${id}" data-product-id="${id}">
         <div id="var_container_${id}"></div>`
      : `<input type="number" class="form-control cantidad" min="1" value="1" step="1" id="cant_${id}" data-product-id="${id}" required>`;
    const celdaSeries = modo === 'moto'
      ? `<div class="serie-container" id="serie_container_${id}"></div>`
      : '-';
    const fila = `
      <tr id="fila_${id}" class="fila-producto" data-modo="${modo}">
        <td>${tipo}</td>
        <td>${codigo}</td>
        <td>${marca}</td>
        <td>${modelo}</td>
        <td class="celda-cantidad">${celdaCantidad}</td>
        <td><input type="number" class="form-control precio" min="0" value="0" step="0.01" id="precio_${id}" required></td>
        <td><span id="sub_${id}">0.00</span></td>
        <td class="col-espacio"></td>
        <td class="celda-series">${celdaSeries}</td>
        <td><span id="pcalc_${id}">0.00</span></td>
        <td class="celda-gastos">
          <div class="d-flex align-items-center justify-content-between gap-2">
            <button type="button" class="btn btn-sm btn-outline-secondary btn-gastos" data-id="${id}" id="btnGastos_${id}">▼ mostrar</button>
            <span id="gastos_${id}">0.00</span>
          </div>
          <div class="alerta-fila" id="alerta_${id}"></div>
        </td>
        <td class="celda-gastos text-end"><span id="neto_${id}">0.00</span></td>
        <td class="col-quitar"><button type="button" class="btn btn-danger btn-sm" title="Quitar producto" onclick="eliminarArticulo(${id})"><i class="bx bx-x"></i></button></td>
      </tr>
      <tr id="filaGastos_${id}" class="fila-gastos" style="display:none">
        <td colspan="8" class="sin-fondo"></td>
        <td colspan="5">
          <div class="p-2">
            <table class="table table-sm table-borderless mb-2 tabla-gastos">
              <thead>
                <tr><th>Gastos por unidad</th><th style="width:150px;">Monto pagado</th><th style="width:110px;" class="text-end">Sin IGV</th></tr>
              </thead>
              <tbody>
                <tr>
                  <td>Servicios logísticos${esMoto ? ' y notariales' : ''} <span class="text-muted small">(incluye IGV)</span></td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="servLog_${id}" data-campo="servLog"></td>
                  <td class="text-end"><span id="servLogSin_${id}">0.00</span></td>
                </tr>
                <tr${gastosSoloMoto}>
                  <td>Tasas y derechos estatales <span class="text-muted small">(inafecto IGV)</span></td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="tasa_${id}" data-campo="tasa"></td>
                  <td class="text-end"><span id="tasaSin_${id}">0.00</span></td>
                </tr>
                <tr${gastosSoloMoto}>
                  <td>Acondicionamiento <span class="text-muted small">(sin IGV)</span></td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="acond_${id}" data-campo="acond"></td>
                  <td class="text-end"><span id="acondSin_${id}">0.00</span></td>
                </tr>
                <tr class="fw-bold border-top">
                  <td></td>
                  <td class="text-end pe-3"><span id="gastosTotal_${id}">0.00</span></td>
                  <td class="text-end"><span id="gastosTotalSin_${id}">0.00</span></td>
                </tr>
              </tbody>
            </table>
            <div class="text-end">IGV gasto adicional x und. <strong class="ms-3" id="igvGasto_${id}">0.00</strong></div>
          </div>
        </td>
      </tr>`;
    document.querySelector("#tablaArticulos tbody").insertAdjacentHTML("beforeend", fila);
    document.querySelector(`#prod_${id} button`).disabled = true;
    if (modo === 'variantes') construirVariantes(id, variantes);
    const $inputCantidad = $(`#cant_${id}`);
    // Disparar manualmente el evento 'input'
    $inputCantidad.trigger('input');
  }

  // Accesorio con variantes: una fila por combinación (color / talla) con la cantidad que llega de cada una
  function construirVariantes(id, variantes) {
    const container = document.getElementById(`var_container_${id}`);
    const tabla = document.createElement("table");
    tabla.className = "table table-sm table-borderless mb-0 tabla-variantes";
    variantes.forEach(function (v) {
      const fila = document.createElement("tr");
      const etiqueta = document.createElement("td");
      etiqueta.className = "text-nowrap align-middle";
      etiqueta.textContent = [v.color, v.talla].filter(Boolean).join(" / ");
      const celda = document.createElement("td");
      celda.style.width = "90px";
      const input = document.createElement("input");
      input.type = "number";
      input.min = "0";
      input.step = "1";
      input.value = "0";
      input.className = "form-control form-control-sm cant-variante";
      input.name = `var_${id}_${v.id}`;
      input.dataset.productId = id;
      input.title = v.codigo;
      celda.appendChild(input);
      fila.appendChild(etiqueta);
      fila.appendChild(celda);
      tabla.appendChild(fila);
    });
    container.appendChild(tabla);
  }

  // Al cambiar la cantidad de una variante, la cantidad de la línea es la suma de todas
  $(document).on('input', '.cant-variante', function () {
    const id = this.dataset.productId;
    this.value = this.value.replace(/\D/g, '');
    let total = 0;
    document.querySelectorAll(`.cant-variante[data-product-id="${id}"]`).forEach(function (campo) {
      total += parseInt(campo.value, 10) || 0;
    });
    $(`#cant_${id}`).val(total).trigger('input');
  });

  $(document).on('keydown', '.cant-variante', function (e) {
    if (["e", "E", "+", "-", "."].includes(e.key)) {
      e.preventDefault();
    }
  });

  $(document).on('input', '.cantidad', function () {
    const $input = $(this);
    const cantidad = parseInt($input.val()) || 0;
    const id = $input.attr('id').split('_')[1];
    const container = document.getElementById(`serie_container_${id}`);

    if (isNaN(cantidad) || cantidad < 1) {
        // Cantidad vacía o inválida (p. ej. mientras se reescribe): no se tocan los campos para no perder lo ingresado
        $input.addClass('is-invalid');
    } else {
        $input.removeClass('is-invalid');

        // Solo las motos llevan unidades (chasis + motor + color). Se conservan las ya llenadas: solo se agregan
        // las que faltan o se quitan las que sobran (desde el final)
        if (document.getElementById(`fila_${id}`).dataset.modo === "moto") {
          while (container.children.length > cantidad) {
            container.lastElementChild.remove();
          }
          for (let i = container.children.length + 1; i <= cantidad; i++) {
            container.appendChild(crearCamposSerie(id, i));
          }
        }
    }

    actualizarSubtotal(id);
  });

  // Chasis (VIN): 17 caracteres alfanuméricos, sin I, O ni Q.  N° motor: hasta 20 alfanuméricos.
  const VIN_VALIDO = /^[A-HJ-NPR-Z0-9]{17}$/;
  const MOTOR_VALIDO = /^[A-Z0-9]{1,20}$/;

  // Crea un campo con su mensaje de error. `limpiar` filtra lo escrito o pegado.
  function crearInput(clase, nombre, placeholder, maxLength, id, limpiar) {
    const input = document.createElement("input");
    input.type = "text";
    input.maxLength = maxLength;
    input.autocomplete = "off";
    input.classList.add("form-control", clase, "mb-1");
    input.name = nombre;
    input.placeholder = placeholder;
    input.dataset.productId = id;

    const msg = document.createElement("small");
    msg.classList.add("text-danger", "mensaje-serie");

    // El mensaje de error va arriba del campo
    const wrapper = document.createElement("div");
    wrapper.appendChild(msg);
    wrapper.appendChild(input);

    input.addEventListener("input", function () {
      const limpio = limpiar(input.value);
      if (limpio !== input.value) input.value = limpio;
      input.classList.remove("is-invalid");
      msg.textContent = "";
    });
    return { input, msg, wrapper };
  }

  // Consulta al servidor si el chasis/serie ya existe (es un valor único)
  function validarSerieRemota(input, msg) {
    fetch(`/validar_serie/?serie=${encodeURIComponent(input.value.trim().toUpperCase())}`)
      .then(res => res.json())
      .then(data => {
        if (data.existe) {
          input.classList.add("is-invalid");
          msg.textContent = "Ya existe";
        } else {
          input.classList.remove("is-invalid");
          msg.textContent = "";
        }
      });
  }

  // Selector del color de una moto (variantes activas del producto). Con un solo color, viene elegido.
  function crearSelectColor(id) {
    const select = document.createElement("select");
    select.className = "form-select form-select-sm color-input mb-1";
    select.name = `color_${id}[]`;
    select.dataset.productId = id;
    select.add(new Option("Color...", ""));
    const variantes = VARIANTES[id] || [];
    variantes.forEach(function (v) { select.add(new Option(v.color, v.id)); });
    if (variantes.length === 1) select.value = String(variantes[0].id);

    const msg = document.createElement("small");
    msg.classList.add("text-danger", "mensaje-serie");
    const wrapper = document.createElement("div");
    wrapper.appendChild(msg);
    wrapper.appendChild(select);
    select.addEventListener("change", function () {
      select.classList.remove("is-invalid");
      msg.textContent = "";
    });
    return wrapper;
  }

  // Una unidad de moto: N° chasis (VIN), N° motor y color
  function crearCamposSerie(id, i) {
    const unidad = document.createElement("div");
    unidad.classList.add("unidad-serie");

    const ch = crearInput("serie-input", `chasis_${id}[]`, `N° chasis (VIN) ${i}`, 17, id,
      v => v.toUpperCase().replace(/[^A-HJ-NPR-Z0-9]/g, ""));
    ch.input.dataset.tipo = "moto";
    ch.input.addEventListener("blur", function () {
      const valor = ch.input.value.trim().toUpperCase();
      if (valor.length === 0) return;
      if (!VIN_VALIDO.test(valor)) {
        ch.input.classList.add("is-invalid");
        ch.msg.textContent = "Debe tener 17 caracteres";
        return;
      }
      validarSerieRemota(ch.input, ch.msg);
    });

    const mo = crearInput("motor-input", `motor_${id}[]`, `N° motor ${i}`, 20, id,
      v => v.toUpperCase().replace(/[^A-Z0-9]/g, ""));

    unidad.appendChild(ch.wrapper);
    unidad.appendChild(mo.wrapper);
    unidad.appendChild(crearSelectColor(id));
    return unidad;
  }

  $(document).on('keydown', '.cantidad', function (e) {
    if (["e", "E", "+", "-", "."].includes(e.key)) {
        e.preventDefault();
    }
  });

  $(document).on('input', '.precio', function () {
    const $input = $(this);
    const valor = $input.val();

    // Permitir solo hasta 2 decimales
    if (!/^\d*(\.\d{0,2})?$/.test(valor)) {
        $input.val(valor.slice(0, -1));  // eliminar el último carácter ingresado
        return;
    }

    const precio = parseFloat(valor);
    const id = $input.attr('id').split('_')[1];

    if (isNaN(precio) || precio <= 0) {
        $input.addClass('is-invalid');
    } else {
        $input.removeClass('is-invalid');
    }

    actualizarSubtotal(id);
  });

  $(document).on('keydown', '.precio', function (e) {
    if (["e", "E", "+", "-"].includes(e.key)) {
        e.preventDefault();
    }
  });


  // Alternar el desplegable de gastos por unidad
  $(document).on('click', '.btn-gastos', function () {
    const id = this.dataset.id;
    const fila = document.getElementById(`filaGastos_${id}`);
    const abierto = fila.style.display !== 'none';
    fila.style.display = abierto ? 'none' : '';
    this.textContent = abierto ? '▼ mostrar' : '▲ ocultar';
  });

  $(document).on('input', '.gasto', function () {
    const valor = this.value;
    // Solo hasta 2 decimales
    if (!/^\d*(\.\d{0,2})?$/.test(valor)) {
      this.value = valor.slice(0, -1);
      return;
    }
    const id = this.id.split('_')[1];
    actualizarSubtotal(id);
  });

  $(document).on('keydown', '.gasto', function (e) {
    if (["e", "E", "+", "-"].includes(e.key)) {
      e.preventDefault();
    }
  });

  function igvPorcentaje() {
    return parseFloat(document.getElementById("entrada_igv").value) || 0;
  }

  // Modo de ingreso del "Precio und": con IGV (por defecto) o sin IGV. La otra columna de precio se calcula.
  let precioConIgv = true;
  const switchConIgv = document.getElementById("switchConIgv");

  function etiquetasModoPrecio() {
    document.getElementById("lblPrecioCalcIgv").innerText = precioConIgv ? "(sin IGV)" : "(con IGV)";
    document.getElementById("lblImporteIgv").innerText = precioConIgv ? "(con IGV)" : "(sin IGV)";
    document.getElementById("lblSwitchIgv").innerText = precioConIgv ? "Con IGV" : "Sin IGV";
  }

  // Cambiar el modo pide confirmación; los precios ya digitados se convierten para que sigan siendo el mismo precio
  switchConIgv.addEventListener("change", function () {
    const quiereConIgv = switchConIgv.checked;
    switchConIgv.checked = precioConIgv;  // se mantiene el modo actual hasta que se confirme
    Swal.fire({
      icon: 'question',
      title: 'Cambiar el modo del precio',
      html: `El <b>Precio und</b> se ingresará <b>${quiereConIgv ? 'con' : 'sin'} IGV</b>.<br>` +
            `Los precios ya digitados se convertirán para conservar el mismo valor.`,
      showCancelButton: true,
      confirmButtonText: 'Sí, cambiar',
      cancelButtonText: 'Cancelar',
      customClass: { popup: 'mi-popup-sw', container: 'mi-container-sw' }
    }).then(function (r) {
      if (!r.isConfirmed) return;
      const factor = 1 + igvPorcentaje() / 100;
      precioConIgv = quiereConIgv;
      switchConIgv.checked = precioConIgv;
      document.querySelectorAll("#tablaArticulos .precio").forEach(function (inp) {
        const v = parseFloat(inp.value) || 0;
        if (v > 0) inp.value = (Math.round((precioConIgv ? v * factor : v / factor) * 100) / 100).toFixed(2);
      });
      etiquetasModoPrecio();
      Object.keys(articulosSeleccionados).forEach(actualizarSubtotal);
      Object.keys(articulosSeleccionados).forEach(mostrarAlertas);
    });
  });

  function actualizarSubtotal(id) {
    let cant = parseFloat(document.getElementById(`cant_${id}`).value) || 0;
    let precio = parseFloat(document.getElementById(`precio_${id}`).value) || 0;
    let servLog = parseFloat(document.getElementById(`servLog_${id}`).value) || 0;
    let tasa = parseFloat(document.getElementById(`tasa_${id}`).value) || 0;
    let acond = parseFloat(document.getElementById(`acond_${id}`).value) || 0;
    // El precio se digita con o sin IGV según el modo; el otro se calcula con el mismo redondeo a 2 decimales
    // que usa el servidor (calcular_costo_neto), así pantalla y BD coinciden. Al servidor siempre va el precio CON IGV.
    const factor = 1 + igvPorcentaje() / 100;
    const precioCon = precioConIgv ? precio : Math.round(precio * factor * 100) / 100;
    const precioSin = precioConIgv ? Math.round(precio / factor * 100) / 100 : precio;
    const subtotal = cant * precioSin;             // base de Sub Total / IGV / Total (siempre sin IGV)
    const importe = cant * precio;                 // Importe: cantidad × precio digitado (según el modo)

    // Valores sin IGV por unidad (se redondean a 2 decimales igual que el servidor)
    const servLogSin = Math.round(servLog / factor * 100) / 100;
    const gastosPagado = servLog + tasa + acond;
    const gastosSin = servLogSin + tasa + acond;
    const neto = precioSin + gastosSin;

    document.getElementById(`sub_${id}`).innerText = importe.toFixed(2);
    document.getElementById(`pcalc_${id}`).innerText = (precioConIgv ? precioSin : precioCon).toFixed(2);
    document.getElementById(`servLogSin_${id}`).innerText = servLogSin.toFixed(2);
    document.getElementById(`tasaSin_${id}`).innerText = tasa.toFixed(2);
    document.getElementById(`acondSin_${id}`).innerText = acond.toFixed(2);
    document.getElementById(`gastosTotal_${id}`).innerText = gastosPagado.toFixed(2);
    document.getElementById(`gastosTotalSin_${id}`).innerText = gastosSin.toFixed(2);
    document.getElementById(`gastos_${id}`).innerText = gastosSin.toFixed(2);
    document.getElementById(`igvGasto_${id}`).innerText = (servLog - servLogSin).toFixed(2);
    document.getElementById(`neto_${id}`).innerText = neto.toFixed(2);

    // Las alertas se calculan siempre, pero se muestran recién al salir del campo (mostrarAlertas)
    const alertas = alertasLinea(id, gastosSin);

    // `precio` y `subtotal` son los valores CON IGV que se envían al servidor; `subtotalSin` alimenta los totales de pantalla
    articulosSeleccionados[id] = {
      cantidad: cant, precio: precioCon, subtotal: cant * precioCon, subtotalSin: subtotal,
      servLog: servLog, tasa: tasa, acond: acond,
      precioSin: precioSin, servLogSin: servLogSin, alertas: alertas,
    };
    calcularTotal();
  }

  function mostrarAlertas(id) {
    const fila = document.getElementById(`fila_${id}`);
    const caja = document.getElementById(`alerta_${id}`);
    if (!fila || !caja || !articulosSeleccionados[id]) return;
    const alertas = articulosSeleccionados[id].alertas || [];
    fila.classList.toggle('fila-alerta', alertas.length > 0);
    caja.innerHTML = alertas.map(t => `<div>⚠ ${t}</div>`).join('');
  }

  // Al salir de cualquier campo de la línea (cantidad, precio, variantes) o de su detalle de gastos se muestran sus alertas.
  // Los campos de gastos están en una fila aparte (`fila-gastos`), por eso se escuchan las dos filas.
  $(document).on('focusout', '#tablaArticulos tr.fila-producto input, #tablaArticulos tr.fila-gastos input', function () {
    const fila = this.closest('tr.fila-producto, tr.fila-gastos');
    const id = fila && fila.id.replace(/^fila(Gastos)?_/, '');
    if (id) mostrarAlertas(id);
  });

  // Alerta suave de una línea (no bloquea; hay que confirmarla al guardar). Misma regla que `_alertas_compra` del servidor:
  // gastos adicionales que suben o bajan más del umbral frente al último ingreso del producto.
  function alertasLinea(id, gastosSin) {
    const r = REF_PROD[id];
    if (!r || !(r.ultimo_gasto > 0)) return [];
    const varGasto = (gastosSin - r.ultimo_gasto) / r.ultimo_gasto * 100;
    if (Math.abs(varGasto) <= REF.umbral_gasto) return [];
    return [`Gastos adicionales S/ ${gastosSin.toFixed(2)}: ${varGasto > 0 ? '+' : ''}${varGasto.toFixed(0)}% frente al último (S/ ${r.ultimo_gasto.toFixed(2)})`];
  }

  // Indicador bajo el Total: cuadra el total digitado de la factura con el calculado
  const totalDocInput = document.getElementById("total_documento");
  const cuadreDoc = document.getElementById("cuadreDocumento");

  function diferenciaDocumento() {
    if (totalDocInput.value === "") return null;
    return (parseFloat(totalDocInput.value) || 0) - (parseFloat(document.getElementById("totalEntrada").innerText) || 0);
  }

  function actualizarCuadre() {
    const dif = diferenciaDocumento();
    cuadreDoc.className = "cuadre-doc";
    if (dif === null) {
      cuadreDoc.textContent = "";
    } else if (Math.abs(dif) <= REF.tolerancia_total) {
      cuadreDoc.classList.add("cuadra");
      cuadreDoc.textContent = "✓ Cuadra con el total calculado";
    } else {
      cuadreDoc.classList.add("no-cuadra");
      cuadreDoc.textContent = `Diferencia S/ ${dif.toFixed(2)} (revisa precios, cantidades y el modo con/sin IGV)`;
    }
  }

  totalDocInput.addEventListener("input", actualizarCuadre);

  function calcularTotal() {
    let subtotal = 0;
    let valorCompra = 0, gastosConIgv = 0, tasasGastos = 0;
    for (let id in articulosSeleccionados) {
      const a = articulosSeleccionados[id];
      subtotal += a.subtotalSin;
      valorCompra += (a.precioSin || 0) * a.cantidad;
      gastosConIgv += (a.servLogSin || 0) * a.cantidad;
      tasasGastos += ((a.tasa || 0) + (a.acond || 0)) * a.cantidad;
    }

    const igvInput = document.getElementById("entrada_igv");
    const igvPercent = parseFloat(igvInput.value) || 0;

    // Totales del documento. Con precios CON IGV el Total es la suma de los importes (lo que dice la factura) y el
    // Sub Total sale de dividirlo; con precios SIN IGV el Sub Total es la suma de los importes y el IGV se le suma.
    // Así el Importe siempre coincide con el Total (modo con IGV) o con el Sub Total (modo sin IGV), sin descuadres de centavos.
    const r2 = n => Math.round(n * 100) / 100;
    let subtotalOK, igvMonto, total;
    if (precioConIgv) {
      total = r2(Object.values(articulosSeleccionados).reduce((s, a) => s + a.subtotal, 0));
      subtotalOK = r2(total / (1 + igvPercent / 100));
      igvMonto = r2(total - subtotalOK);
    } else {
      subtotalOK = r2(subtotal);
      igvMonto = r2(subtotalOK * igvPercent / 100);
      total = r2(subtotalOK + igvMonto);
    }

    // Resumen de costo real
    const costoNetoReal = valorCompra + gastosConIgv + tasasGastos;
    const igvFactura = igvMonto;
    const igvServLog = Object.values(articulosSeleccionados)
      .reduce((s, a) => s + ((a.servLog || 0) - (a.servLogSin || 0)) * a.cantidad, 0);
    document.getElementById("resCostoNetoReal").innerText = costoNetoReal.toFixed(2);
    document.getElementById("resIgvGastos").innerText = igvServLog.toFixed(2);
    document.getElementById("resIgvRecuperable").innerText = (igvFactura + igvServLog).toFixed(2);

    document.getElementById("subtotalEntrada").innerText = subtotalOK.toFixed(2);
    document.getElementById("igvValorEntrada").innerText = igvPercent.toFixed(2);
    document.getElementById("igvEntrada").innerText = igvMonto.toFixed(2);
    document.getElementById("totalEntrada").innerText = total.toFixed(2);
    actualizarCuadre();
  }

  function eliminarArticulo(id) {
    delete articulosSeleccionados[id];
    document.getElementById(`fila_${id}`).remove();
    document.getElementById(`filaGastos_${id}`).remove();
    document.querySelector(`#prod_${id} button`).disabled = false;
    calcularTotal();
  }


  document.getElementById("formEntrada").addEventListener("submit", function(e) {
    e.preventDefault();

    let valid = true;
    const numDoc = numDocInput.value.trim();
    if (!numDoc) {
      avisar("Debe ingresar número de documento.");
      return;
    }

    numDocInput.value = numDoc;
  
    if (Object.keys(articulosSeleccionados).length === 0) {
      avisar("Debe agregar al menos un producto.");
      return;
    }
  
    for (let id in articulosSeleccionados) {
      const art = articulosSeleccionados[id];
      if (art.cantidad <= 0 || art.precio <= 0) {
        avisar("La cantidad y el precio deben ser mayores a cero.");
        return;
      }
    }

    // Chasis (único), N° motor y color de cada moto
    const serieInputs = document.querySelectorAll(".serie-input, .motor-input, .color-input");
    const seriesSet = new Set();

    for (const input of serieInputs) {
        const valor = input.value.trim().toUpperCase(); // Convertir a mayúsculas
        const mensaje = input.parentElement.querySelector(".mensaje-serie");
        const marcarError = (texto) => {
            input.classList.add("is-invalid");
            if (mensaje) mensaje.textContent = texto;
            valid = false;
        };

        // Vacío
        if (valor === "") {
            marcarError(input.classList.contains("color-input") ? "Elige el color" : "Campo obligatorio");
            continue;
        }

        // Color: con tener uno elegido basta
        if (input.classList.contains("color-input")) continue;

        // N° motor: solo formato (puede repetirse entre unidades)
        if (input.classList.contains("motor-input")) {
            if (!MOTOR_VALIDO.test(valor)) marcarError("Hasta 20 caracteres alfanuméricos");
            continue;
        }

        // Chasis de moto: VIN de 17 caracteres sin I, O, Q
        if (input.dataset.tipo === "moto" && !VIN_VALIDO.test(valor)) {
            marcarError("Debe tener 17 caracteres");
            continue;
        }

        // Repetido localmente
        if (seriesSet.has(valor)) {
            marcarError("Repetido en la lista");
            continue;
        } else {
            seriesSet.add(valor);
        }

        // Ya marcado como inválido por el validador remoto (por duplicado en BD)
        if (input.classList.contains("is-invalid")) {
            valid = false;
        }
    }

    if (!valid) {
        avisar("Por favor, corrige los errores en los campos de chasis/serie y N° motor:", [
          "Verifica que estén llenos",
          "El chasis (VIN) debe tener 17 caracteres, sin las letras I, O ni Q",
          "El chasis/serie no debe repetirse ni existir en el sistema."
        ]);
        return;
    }
  
    if (documentoDuplicado) {
      avisar("Este proveedor ya tiene registrado ese N° de documento. Revisa el N° o el proveedor.");
      return;
    }

    // El total digitado de la factura debe cuadrar con el calculado (bloquea: detecta precios, cantidades o modo con/sin IGV mal puestos)
    const dif = diferenciaDocumento();
    if (dif === null) {
      avisar("Ingresa el total de la factura (campo «Total según factura») para verificar que cuadre.");
      totalDocInput.focus();
      return;
    }
    if (Math.abs(dif) > REF.tolerancia_total) {
      avisar(`El total de la factura no cuadra con el calculado (diferencia S/ ${dif.toFixed(2)}).`, [
        "Revisa los precios y las cantidades",
        "Revisa si el modo de precio (con IGV / sin IGV) es el correcto",
      ]);
      totalDocInput.focus();
      return;
    }

    const form = this;
    const alertasCompra = [];
    Object.entries(articulosSeleccionados).forEach(([id, a]) => {
      (a.alertas || []).forEach(t => alertasCompra.push(`${esc(nombresProd[id] || id)}: ${t}`));
    });

    // Resumen antes de guardar: con alertas exige marcar que se revisaron
    const filas = Object.entries(articulosSeleccionados).map(([id, a]) =>
      `<tr><td class="text-start">${esc(nombresProd[id] || id)}</td><td>${a.cantidad}</td>` +
      `<td>${(parseFloat(document.getElementById(`precio_${id}`).value) || 0).toFixed(2)}</td>` +
      `<td>${document.getElementById(`sub_${id}`).innerText}</td></tr>`).join('');
    const opcionTexto = sel => esc(sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : '');
    const modoTexto = precioConIgv ? 'con IGV' : 'sin IGV';
    const htmlResumen = `
      <div class="text-start small">
        <div><b>Proveedor:</b> ${opcionTexto(proveedorSelect)}</div>
        <div><b>Documento:</b> ${opcionTexto(tipoDocSelect)} ${esc(numDoc)}</div>
        <table class="table table-sm mt-2 mb-2">
          <thead><tr><th class="text-start">Producto</th><th>Cant.</th><th>Precio (${modoTexto})</th><th>Importe (${modoTexto})</th></tr></thead>
          <tbody>${filas}</tbody>
        </table>
        <div class="text-end">Sub Total: <b>S/ ${document.getElementById("subtotalEntrada").innerText}</b>
          · IGV: <b>S/ ${document.getElementById("igvEntrada").innerText}</b>
          · Total: <b>S/ ${document.getElementById("totalEntrada").innerText}</b></div>
        <div class="text-end text-success">✓ Cuadra con el total de la factura (S/ ${parseFloat(totalDocInput.value).toFixed(2)})</div>
        ${alertasCompra.length ? `<div class="alert alert-warning mt-2 mb-0 py-2"><b>Alertas:</b><ul class="mb-0">${alertasCompra.map(t => `<li>${t}</li>`).join('')}</ul></div>` : ''}
      </div>`;

    Swal.fire({
      icon: alertasCompra.length ? 'warning' : 'question',
      title: 'Revisa la compra antes de guardar',
      html: htmlResumen,
      width: 720,
      input: alertasCompra.length ? 'checkbox' : undefined,
      inputPlaceholder: 'Revisé las alertas y los datos son correctos',
      inputValidator: alertasCompra.length ? (v => v ? undefined : 'Marca la casilla para continuar') : undefined,
      showCancelButton: true,
      confirmButtonText: 'Guardar compra',
      cancelButtonText: 'Volver a revisar',
      customClass: { popup: 'mi-popup-sw', container: 'mi-container-sw' }
    }).then(function (r) {
      if (!r.isConfirmed) return;
      enviarCompra(form, alertasCompra.length > 0);
    });
  });

  // Escapa texto para meterlo en el HTML de los avisos
  function esc(t) {
    return String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  // Agrega los campos calculados al formulario y lo envía. Quita antes los de un intento anterior (por si se canceló el resumen).
  function enviarCompra(form, conAlertas) {
    form.querySelectorAll('.campo-calculado').forEach(el => el.remove());
    const agregar = (name, value) => {
      const input = document.createElement("input");
      input.type = "hidden";
      input.className = "campo-calculado";
      input.name = name;
      input.value = value;
      form.appendChild(input);
    };

    agregar("articulos", JSON.stringify(
      Object.entries(articulosSeleccionados).map(([id, datos]) => ({
        id: parseInt(id),
        cantidad: datos.cantidad,
        precio: datos.precio,
        subtotal: datos.subtotal,
        serv_log_con_igv: datos.servLog,
        tasa: datos.tasa,
        acond: datos.acond,
      }))
    ));
    // También pasar subtotal, monto_igv y total como inputs ocultos
    agregar("subtotal_entrada", parseFloat(document.getElementById("subtotalEntrada").innerText));
    agregar("montoIgv_entrada", parseFloat(document.getElementById("igvEntrada").innerText));
    agregar("total_entrada", parseFloat(document.getElementById("totalEntrada").innerText));
    agregar("precio_con_igv", precioConIgv ? "1" : "0");   // modo en que se digitó el precio (el detalle lo muestra igual)
    agregar("alertas_confirmadas", conAlertas ? "1" : "0");

    form.submit();
  }

  /*****  AGREGAR PROVEEDOR  ******/
  const btnAgregarProveedor = document.getElementById('btnAgregarProveedor');
  const modal = document.getElementById('modalProveedor');
  const modalContent = document.getElementById('modalProveedorContent');

  btnAgregarProveedor.addEventListener('click', function () {
      const url = btnAgregarProveedor.dataset.url;
      const bootstrapModal = new bootstrap.Modal(modal, {
          backdrop: 'static',   // No se cierra al hacer clic fuera
          keyboard: false       // No se cierra con ESC
      });
      bootstrapModal.show();


      modalContent.innerHTML = '<p class="text-center p-3">Cargando formulario...</p>';

      fetch(url, {
          headers: {
              'X-Requested-With': 'XMLHttpRequest'
          }
      })
      .then(response => response.json())
      .then(data => {
          modalContent.innerHTML = data.html;
            
          // Inicializar el script de validaciones del modal cargado
          if (window.inicializarRegistroProveedor) {
              window.inicializarRegistroProveedor();
          }
      })
      .catch(() => {
          modalContent.innerHTML = '<p class="text-danger text-center p-3">Error al cargar el formulario.</p>';
      });
  });

  // Delegar el submit del formulario dentro del modal
  document.addEventListener('submit', function (e) {
      if (e.target && e.target.id === 'formRegistroProv') {
          e.preventDefault();
          const form = e.target;
          const formData = new FormData(form);
          const url = btnAgregarProveedor.dataset.url;

          Swal.fire({
              title: 'Procesando...',
              text: 'Por favor espera',
              allowOutsideClick: false,
              allowEscapeKey: false,
              customClass: {
                  popup: 'mi-popup-sw',
                  container: 'mi-container-sw'
              },
              didOpen: () => {
                  Swal.showLoading();
              }
          });

          fetch(url, {
              method: 'POST',
              headers: {
                  'X-Requested-With': 'XMLHttpRequest'
              },
              body: formData
          })
          .then(response => response.json())
          .then(data => {
              // Ocultar el loading
              Swal.close();
              if (data.success) {
                  Swal.fire({
                      icon: 'success',
                      title: 'Proveedor registrado',
                      text: 'El Proveedor fue registrado correctamente',
                      timer: 2000,
                      showConfirmButton: false,
                      customClass: {
                          popup: 'mi-popup-sw',
                          container: 'mi-container-sw'
                      }
                  });
                  const modalInstance = bootstrap.Modal.getInstance(modal);
                  modalInstance.hide();
                    
                  // Aquí puedes actualizar el selector de proveedores si deseas
                  // Por ejemplo, agregar el nuevo proveedor al <select>
                  const selectProveedor = document.getElementById('proveedor');
                  const option = document.createElement('option');
                  option.value = data.proveedor.id;
                  option.text = data.proveedor.nombre;
                  option.dataset.ruc = data.proveedor.ruc || '';
                  option.selected = true;
                  selectProveedor.appendChild(option);
                  selectProveedor.dispatchEvent(new Event('change'));   // actualiza el buscador por RUC

              } else {
                  modalContent.innerHTML = data.html;
              }
          })
          .catch(error => {
              // Ocultar el loading
              Swal.close();
              console.error('Error al guardar el proveedor:', error);
              Swal.fire({
                  icon: 'error',
                  title: 'Error',
                  text: 'Hubo un problema al guardar el proveedor.',
                  customClass: {
                      popup: 'mi-popup-sw',
                      container: 'mi-container-sw'
                  }
              });
          });
      }
  });  
  