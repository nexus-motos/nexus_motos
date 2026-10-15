  $(document).ready(function() {
    //forma 1
    var tablaPrd = $('#tablaProductosDT').DataTable({
      paging: false,
      scrollY: '50vh',
      scrollCollapse: true,
      fixedHeader: true,
      autoWidth: false,
      language: {
        info: "Mostrando _TOTAL_ articulos",
        infoEmpty: "No hay articulos disponibles",
        zeroRecords: "No se encontraron articulos",
        emptyTable: "No hay articulos en la tabla",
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

  numDocInput.addEventListener('blur', function () {
    const numDoc = numDocInput.value.trim();
    if (!numDoc) {
      numDocInput.value = "";
      comentNumDoc.textContent = "";
      numDocInput.classList.remove('is-invalid');
      return;
    }

    overlay.style.display = 'flex';
  
    fetch(`?num_doc=${numDoc}`)
      .then(response => response.json())
      .then(data => {
        if (data.existeNumDoc) {
          comentNumDoc.textContent = `El N° Doc. "${numDoc}" ya ha sido registrado.`;
          numDocInput.classList.add('is-invalid');
          numDocInput.value = '';
        }else{
          comentNumDoc.textContent = "";
          numDocInput.classList.remove('is-invalid');
        }
      })
      .catch(error => {
          console.error("Error al verificar N° Doc.:", error);
          comentNumDoc.textContent = `Ocurrió un error al verificar el N° Doc. "${numDoc}".`;
          numDocInput.classList.add('is-invalid');
          numDocInput.value = '';
      })
      .finally(() => {
          overlay.style.display = 'none';
      });
  });
  
  
  let articulosSeleccionados = {};

  function agregarArticulo(id, nombre, modelo, marca, categoria) {
    if (articulosSeleccionados[id]) return;

    articulosSeleccionados[id] = { cantidad: 1, precio: 0, subtotal: 0, servLog: 0, tasa: 0, acond: 0 };
    const fila = `
      <tr id="fila_${id}">
        <td>${nombre}</td>
        <td>${modelo}</td>
        <td>${marca}</td>
        <td>${categoria}</td>
        <td><input type="number" class="form-control cantidad" min="1" value="1" step="1" id="cant_${id}" data-product-id="${id}" required></td>
        <td><input type="number" class="form-control precio" min="0" value="0" step="0.01" id="precio_${id}" required></td>
        <td><div class="serie-container mt-2" id="serie_container_${id}">
            <div>
              <input type="text" maxlength="40" class="form-control serie-input mb-1" name="serie_${id}[]" placeholder="Serie 1" data-product-id="${id}">
              <small class="text-danger mensaje-serie"></small>
              </div>
            </div>
        </td>
        <td><span id="sub_${id}">0.00</span></td>
        <td class="text-nowrap" style="background:#fffde0;">
          <span id="gastos_${id}">0.00</span>
          <button type="button" class="btn btn-sm btn-outline-secondary ms-1 btn-gastos" data-id="${id}" id="btnGastos_${id}">▼ editar</button>
        </td>
        <td><span id="neto_${id}">0.00</span></td>
        <td><button type="button" class="btn btn-danger btn-sm" onclick="eliminarArticulo(${id})"><i class="bx bx-x"></i></button></td>
      </tr>
      <tr id="filaGastos_${id}" style="display:none; background:#fffde0;">
        <td colspan="11">
          <div class="p-2" style="max-width:640px;">
            <table class="table table-sm table-borderless mb-2" style="background:transparent;">
              <thead>
                <tr><th>Gastos por unidad</th><th style="width:150px;">Monto pagado</th><th style="width:110px;" class="text-end">Sin IGV</th><th></th></tr>
              </thead>
              <tbody>
                <tr>
                  <td>Servicios logísticos y notariales</td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="servLog_${id}" data-campo="servLog"></td>
                  <td class="text-end"><span id="servLogSin_${id}">0.00</span></td>
                  <td class="text-muted small">(incluye IGV)</td>
                </tr>
                <tr>
                  <td>Tasas y derechos estatales</td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="tasa_${id}" data-campo="tasa"></td>
                  <td class="text-end"><span id="tasaSin_${id}">0.00</span></td>
                  <td class="text-muted small">(inafecto)</td>
                </tr>
                <tr>
                  <td>Acondicionamiento</td>
                  <td><input type="number" class="form-control form-control-sm gasto" min="0" step="0.01" value="0" id="acond_${id}" data-campo="acond"></td>
                  <td class="text-end"><span id="acondSin_${id}">0.00</span></td>
                  <td class="text-muted small">(sin IGV)</td>
                </tr>
                <tr class="fw-bold border-top">
                  <td></td>
                  <td><span id="gastosTotal_${id}">0.00</span></td>
                  <td class="text-end"><span id="gastosTotalSin_${id}">0.00</span></td>
                  <td></td>
                </tr>
              </tbody>
            </table>
            <div class="fw-bold">COSTO NETO x UND = Precio sin IGV <span id="detPrecioSin_${id}">0.00</span> + Gastos sin IGV <span id="detGastosSin_${id}">0.00</span> = <span id="detNeto_${id}">0.00</span></div>
          </div>
        </td>
      </tr>`;
    document.querySelector("#tablaArticulos tbody").insertAdjacentHTML("beforeend", fila);
    document.querySelector(`#prod_${id} button`).disabled = true;
    const $inputCantidad = $(`#cant_${id}`);
    // Disparar manualmente el evento 'input'
    $inputCantidad.trigger('input');
  }

  $(document).on('input', '.cantidad', function () {
    const $input = $(this);
    const cantidad = parseInt($input.val()) || 0;
    const id = $input.attr('id').split('_')[1];
    const container = document.getElementById(`serie_container_${id}`);
    container.innerHTML = ""; // Limpiar anteriores

    if (isNaN(cantidad) || cantidad < 1) {
        $input.addClass('is-invalid');
    } else {
        $input.removeClass('is-invalid');
    }

    for (let i = 1; i <= cantidad; i++) {
      const input = document.createElement("input");
      input.type = "text";
      input.maxLength = 40;
      input.classList.add("form-control", "serie-input", "mb-1");
      input.name = `serie_${id}[]`;
      input.placeholder = `Serie ${i}`;
      input.dataset.productId = id;

      const msg = document.createElement("small");
      msg.classList.add("text-danger", "mensaje-serie");

      const wrapper = document.createElement("div");
      wrapper.appendChild(input);
      wrapper.appendChild(msg);

      container.appendChild(wrapper);

      // Validación al salir del input
      input.addEventListener("blur", function () {
          const valor = input.value.trim().toUpperCase();
          if (valor.length > 0) {
              fetch(`/validar_serie/?serie=${valor}`)
                  .then(res => res.json())
                  .then(data => {
                      if (data.existe) {
                          input.classList.add("is-invalid");
                          msg.textContent = "Ya existe";
                          console.log("exis");
                      } else {
                          input.classList.remove("is-invalid");
                          msg.textContent = "";
                          console.log("no exis");
                      }
                  });
          }
      });
    }

    actualizarSubtotal(id);
  });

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
    this.textContent = abierto ? '▼ editar' : '▲ editar';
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

  function actualizarSubtotal(id) {
    let cant = parseFloat(document.getElementById(`cant_${id}`).value) || 0;
    let precio = parseFloat(document.getElementById(`precio_${id}`).value) || 0;
    let servLog = parseFloat(document.getElementById(`servLog_${id}`).value) || 0;
    let tasa = parseFloat(document.getElementById(`tasa_${id}`).value) || 0;
    let acond = parseFloat(document.getElementById(`acond_${id}`).value) || 0;
    let subtotal = cant * precio;

    // Valores sin IGV por unidad (se redondean a 2 decimales igual que el servidor)
    const factor = 1 + igvPorcentaje() / 100;
    const precioSin = Math.round(precio / factor * 100) / 100;
    const servLogSin = Math.round(servLog / factor * 100) / 100;
    const gastosPagado = servLog + tasa + acond;
    const gastosSin = servLogSin + tasa + acond;
    const neto = precioSin + gastosSin;

    document.getElementById(`sub_${id}`).innerText = subtotal.toFixed(2);
    document.getElementById(`servLogSin_${id}`).innerText = servLogSin.toFixed(2);
    document.getElementById(`tasaSin_${id}`).innerText = tasa.toFixed(2);
    document.getElementById(`acondSin_${id}`).innerText = acond.toFixed(2);
    document.getElementById(`gastosTotal_${id}`).innerText = gastosPagado.toFixed(2);
    document.getElementById(`gastosTotalSin_${id}`).innerText = gastosSin.toFixed(2);
    document.getElementById(`gastos_${id}`).innerText = gastosPagado.toFixed(2);
    document.getElementById(`detPrecioSin_${id}`).innerText = precioSin.toFixed(2);
    document.getElementById(`detGastosSin_${id}`).innerText = gastosSin.toFixed(2);
    document.getElementById(`detNeto_${id}`).innerText = neto.toFixed(2);
    document.getElementById(`neto_${id}`).innerText = neto.toFixed(2);

    articulosSeleccionados[id] = {
      cantidad: cant, precio: precio, subtotal: subtotal,
      servLog: servLog, tasa: tasa, acond: acond,
      precioSin: precioSin, servLogSin: servLogSin,
    };
    calcularTotal();
  }

  function calcularTotal() {
    let subtotal = 0;
    let valorCompra = 0, gastosConIgv = 0, tasasGastos = 0;
    for (let id in articulosSeleccionados) {
      const a = articulosSeleccionados[id];
      subtotal += a.subtotal;
      valorCompra += (a.precioSin || 0) * a.cantidad;
      gastosConIgv += (a.servLogSin || 0) * a.cantidad;
      tasasGastos += ((a.tasa || 0) + (a.acond || 0)) * a.cantidad;
    }

    const igvInput = document.getElementById("entrada_igv");
    const igvPercent = parseFloat(igvInput.value) || 0;

    // Resumen de costo real
    const costoNetoReal = valorCompra + gastosConIgv + tasasGastos;
    const igvFactura = subtotal - subtotal / (1 + igvPercent / 100);
    const igvServLog = Object.values(articulosSeleccionados)
      .reduce((s, a) => s + ((a.servLog || 0) - (a.servLogSin || 0)) * a.cantidad, 0);
    document.getElementById("resValorCompra").innerText = valorCompra.toFixed(2);
    document.getElementById("resGastosConIgv").innerText = gastosConIgv.toFixed(2);
    document.getElementById("resTasasGastos").innerText = tasasGastos.toFixed(2);
    document.getElementById("resCostoNetoReal").innerText = costoNetoReal.toFixed(2);
    document.getElementById("resIgvRecuperable").innerText = (igvFactura + igvServLog).toFixed(2);

    const subtotalOK = subtotal / (1 + (igvPercent / 100));
    const igvMonto = subtotalOK * (igvPercent / 100);
    const total = subtotal;
  
    document.getElementById("subtotalEntrada").innerText = subtotalOK.toFixed(2);
    document.getElementById("igvValorEntrada").innerText = igvPercent.toFixed(2);
    document.getElementById("igvEntrada").innerText = igvMonto.toFixed(2);
    document.getElementById("totalEntrada").innerText = total.toFixed(2);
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
      alert("Debe ingresar número de documento.");
      return;
    }

    numDocInput.value = numDoc;
  
    if (Object.keys(articulosSeleccionados).length === 0) {
      alert("Debe agregar al menos un producto.");
      return;
    }
  
    for (let id in articulosSeleccionados) {
      const art = articulosSeleccionados[id];
      if (art.cantidad <= 0 || art.precio <= 0) {
        alert("La cantidad y el precio deben ser mayores a cero.");
        return;
      }
    }

    const serieInputs = document.querySelectorAll(".serie-input");
    const seriesSet = new Set();

    for (const input of serieInputs) {
        const valor = input.value.trim().toUpperCase(); // Convertir a mayúsculas
        const mensaje = input.parentElement.querySelector(".mensaje-serie");

        // Vacío
        if (valor === "") {
            input.classList.add("is-invalid");
            if (mensaje) mensaje.textContent = "Campo obligatorio";
            valid = false;
            continue;
        }

        // Repetido localmente
        if (seriesSet.has(valor)) {
            input.classList.add("is-invalid");
            if (mensaje) mensaje.textContent = "Serie repetida en la lista";
            valid = false;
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
        alert("Por favor, corrige los errores en los campos de serie:\n- Verifica que estén llenos\n- Que no se repitan\n- Que no existan en el sistema.");
        return;
    }
  
    const inputHidden = document.createElement("input");
    inputHidden.type = "hidden";
    inputHidden.name = "articulos";
    inputHidden.value = JSON.stringify(
      Object.entries(articulosSeleccionados).map(([id, datos]) => ({
        id: parseInt(id),
        cantidad: datos.cantidad,
        precio: datos.precio,
        subtotal: datos.subtotal,
        serv_log_con_igv: datos.servLog,
        tasa: datos.tasa,
        acond: datos.acond,
      }))
    );
  
    // También pasar subtotal, monto_igv y total como inputs ocultos
    const inputSubtotal = document.createElement("input");
    inputSubtotal.type = "hidden";
    inputSubtotal.name = "subtotal_entrada";
    inputSubtotal.value = parseFloat(document.getElementById("subtotalEntrada").innerText);

    const inputMontoIgv = document.createElement("input");
    inputMontoIgv.type = "hidden";
    inputMontoIgv.name = "montoIgv_entrada";
    inputMontoIgv.value = parseFloat(document.getElementById("igvEntrada").innerText);
  
    const inputTotal = document.createElement("input");
    inputTotal.type = "hidden";
    inputTotal.name = "total_entrada";
    inputTotal.value = parseFloat(document.getElementById("totalEntrada").innerText);
  
    this.appendChild(inputHidden);
    this.appendChild(inputSubtotal);
    this.appendChild(inputMontoIgv);
    this.appendChild(inputTotal);
  
    this.submit();
  });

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
                  option.selected = true;
                  selectProveedor.appendChild(option);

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
  