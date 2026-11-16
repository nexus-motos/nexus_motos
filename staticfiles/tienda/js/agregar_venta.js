document.addEventListener('DOMContentLoaded', function () {
    // Una línea por producto, o por (producto, variante) si el producto maneja color/talla. La clave es "id" o "id-idVariante".
    const articulosSeleccionados = {};
    let igvPorcentaje = 18;

    // Aviso con SweetAlert2 (igual que el resto del sistema) en lugar del alert() nativo del navegador.
    // Las clases mi-popup-sw / mi-container-sw lo dejan por encima del modal "Seleccionar artículos".
    function avisar(mensaje) {
      Swal.fire({
        icon: 'warning',
        title: 'Revisa los datos',
        text: mensaje,
        confirmButtonText: 'Aceptar',
        customClass: { popup: 'mi-popup-sw', container: 'mi-container-sw' }
      });
    }

    // Variantes activas de cada producto con su stock: { idProducto: [{id, color, talla, etiqueta, codigo, stock}] }
    const VARIANTES = JSON.parse((document.getElementById('variantes-data') || { textContent: '{}' }).textContent);

    // En el modal, los productos con variantes llevan un selector (COLOR / TALLA y su stock) en la columna "Variante".
    // Se agrega antes de iniciar DataTables para que viaje con la fila.
    Object.keys(VARIANTES).forEach(function (prodId) {
      const fila = document.getElementById(`prod_${prodId}`);
      if (!fila) return;
      const celda = fila.querySelector('td.celda-variante');
      const select = document.createElement('select');
      select.className = 'form-select form-select-sm sel-variante';
      select.id = `varsel_${prodId}`;
      select.add(new Option('Variante...', ''));
      VARIANTES[prodId].forEach(function (v) {
        const opcion = new Option(`${v.etiqueta} (${v.stock})`, v.id);
        if (v.stock <= 0) opcion.disabled = true;
        select.add(opcion);
      });
      celda.textContent = '';
      celda.appendChild(select);
    });

    // Variante elegida para un producto: null si no maneja variantes, false si aún no eligió ninguna
    window.varianteElegida = function (prodId) {
      const select = document.getElementById(`varsel_${prodId}`);
      return select ? (select.value || false) : null;
    };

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
      columnDefs: [{ orderable: false, targets: [0, 6, 7] }],  // imagen, variante y botón "+"
      order: [[2, 'asc'], [3, 'asc'], [4, 'asc']]              // tipo, marca, modelo
    });

    // Al abrir el modal, reajusta columnas
    $('#modalProductos').on('shown.bs.modal', function () {
      setTimeout(function () {
        tablaPrd.columns.adjust().draw();
      }, 100);
    });
  
    const tablaArticulosBody = document.querySelector('#tablaArticulos tbody');
    const igvInput = document.getElementById('igv');
    const ventaSubtotalSpan = document.getElementById('venta_subtotal_span');
    const ventaIGVSpan = document.getElementById('venta_igv_span');
    const ventaTotalSpan = document.getElementById('venta_total_span');
    const metodoPagoSelect = document.getElementById('metodo_pago');
    const montoEfectivoInput = document.getElementById('monto_efectivo');
    const montoTransferenciaInput = document.getElementById('monto_transferencia');
    const comprobanteTransferenciaSeccion = document.getElementById('comprobante_transferencia_seccion');
    const comprobanteTransferenciaInput = document.getElementById('comprobante_transferencia');

    const errorSpan = document.getElementById('error_efectivo');
    
    const overlay = document.getElementById('loadingOverlay');
  
    /*igvInput.addEventListener('input', function () {
      igvPorcentaje = parseFloat(this.value) || 0;
      actualizarTotales();
    });*/
  

    metodoPagoSelect.addEventListener('change', function () {
      const metodo = this.options[this.selectedIndex].text.toLowerCase();
      const totalVenta = parseFloat(ventaTotalSpan.textContent) || 0;
      errorSpan.style.display = 'none';

      if (metodo === 'efectivo') {
        montoEfectivoInput.value = totalVenta.toFixed(2);
        montoEfectivoInput.readOnly = true;
      } else if (metodo === 'transferencia') {
        montoEfectivoInput.value = '0.00';
        montoEfectivoInput.readOnly = true;
      } else if (metodo === 'efectivo/transferencia') {
        montoEfectivoInput.value = '';
        montoEfectivoInput.readOnly = false;
      }

      const requiereComprobante = (metodo === 'transferencia' || metodo === 'efectivo/transferencia');
      comprobanteTransferenciaSeccion.style.display = requiereComprobante ? 'flex' : 'none';
      comprobanteTransferenciaInput.required = requiereComprobante;
      if (!requiereComprobante) comprobanteTransferenciaInput.value = '';

      actualizarMontoTransferencia();
    });

    montoEfectivoInput.addEventListener('input', function () {
        actualizarMontoTransferencia();
    });

    document.getElementById("comprobante").addEventListener("change", function () {
        const selected = this.options[this.selectedIndex];
        const descripcion = selected.getAttribute("data-descripcion");
        document.getElementById("venta_tipo_comprobante").value = descripcion;

        const tipoDocID = document.getElementById("comprobante").value;
        if (!tipoDocID) {
          document.getElementById("venta_nro_documento").value = "";
          return;
        }

        overlay.style.display = 'flex';
      
        fetch(`?tipo_doc_id=${tipoDocID}`)
          .then(response => response.json())
          .then(data => {
            document.getElementById("venta_nro_documento").value = data.numero;
          })
          .catch(error => console.error("Error al obtener número de documento:", error))
          .finally(() => {
              overlay.style.display = 'none';
          });

    });

    document.getElementById("formularioVenta").addEventListener("submit", function (e) {
        e.preventDefault();
        const tablaArticulos = document.querySelector("#tablaArticulos tbody");
        if (tablaArticulos.children.length === 0) {
            avisar("Debe agregar al menos un producto a la venta.");
            return;
        }

        for (let id in articulosSeleccionados) {
            const art = articulosSeleccionados[id];
            const inputCantidad = document.getElementById(`cant_${id}`);
            const cantidad = parseInt(inputCantidad.value);
            const stock = art.stock;

            if (isNaN(cantidad) || cantidad <= 0 || art.precio <= 0) {
                avisar("La cantidad y el precio deben ser mayores a cero.");
                return;
            }

            // VALIDACIÓN DE STOCK
            if (cantidad > stock) {
                avisar(`La cantidad de ${art.nombre}${art.etiqueta ? ' ' + art.etiqueta : ''} supera el stock disponible (${stock}).`);
                inputCantidad.classList.add('is-invalid'); // Marca el input en rojo
                return;
            } else {
                inputCantidad.classList.remove('is-invalid');
            }
        }

        const totalVentaF = parseFloat(ventaTotalSpan.textContent) || 0;
        const montoEfectivoF = parseFloat(montoEfectivoInput.value) || 0;
        const metodoF = metodoPagoSelect.options[metodoPagoSelect.selectedIndex].text.toLowerCase();

        if (metodoF === 'efectivo/transferencia' && (montoEfectivoF === 0 || montoEfectivoF >= totalVentaF)) {
            avisar("Verifica el monto en efectivo antes de continuar.");
            return;
        }

        if (metodoF === 'transferencia' || metodoF === 'efectivo/transferencia') {
            const archivo = comprobanteTransferenciaInput.files[0];
            const extensionesPermitidas = ["image/jpeg", "image/jpg", "image/png"];
            if (!archivo) {
                avisar("Debe adjuntar el comprobante de transferencia.");
                return;
            }
            if (!extensionesPermitidas.includes(archivo.type)) {
                avisar("El comprobante de transferencia debe ser una imagen (.jpg, .jpeg, .png).");
                return;
            }
        }

        document.getElementById("productos_json").value = JSON.stringify(
            Object.entries(articulosSeleccionados).map(([clave, datos]) => ({
              id: parseInt(datos.prodId),
              variante_id: datos.varianteId,
              cantidad: datos.cantidad,
              precio: datos.precio,
              costo: datos.costo,
              descuentoT: datos.descuentoT,
              subtotal: datos.subtotal,
            }))
        );

        // Resumen de la venta: nada se guarda hasta que se confirma en el modal
        const form = this;
        const esc = t => String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
        const textoOpcion = sel => esc(sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : '');
        const dinero = v => (parseFloat(v) || 0).toFixed(2);

        const filasResumen = Object.keys(articulosSeleccionados).map(function (clave) {
            const art = articulosSeleccionados[clave];
            return `<tr><td class="text-start">${esc(art.nombre)}${art.etiqueta ? `<br><small class="text-muted">${esc(art.etiqueta)}</small>` : ''}</td>` +
                   `<td>${art.cantidad}</td>` +
                   `<td>${document.getElementById(`psin_${clave}`).textContent}</td>` +
                   `<td>${document.getElementById(`total_${clave}`).textContent}</td></tr>`;
        }).join('');

        const conTransferencia = metodoF === 'transferencia' || metodoF === 'efectivo/transferencia';
        const archivoComprobante = comprobanteTransferenciaInput.files[0];
        const htmlResumen = `
          <div class="text-start small">
            <div><b>Cliente:</b> ${textoOpcion(document.getElementById('cliente'))}</div>
            <div><b>Comprobante:</b> ${textoOpcion(document.getElementById('comprobante'))} ${esc(document.getElementById('venta_nro_documento').value)}</div>
            <table class="table table-sm mt-2 mb-2">
              <thead><tr><th class="text-start">Producto</th><th>Cant.</th><th>Precio und (sin IGV)</th><th>Total (sin IGV)</th></tr></thead>
              <tbody>${filasResumen}</tbody>
            </table>
            <div class="text-end">Subtotal: <b>S/ ${ventaSubtotalSpan.textContent}</b>
              · IGV: <b>S/ ${ventaIGVSpan.textContent}</b>
              · Total: <b>S/ ${ventaTotalSpan.textContent}</b></div>
            <hr class="my-2">
            <div><b>Método de pago:</b> ${textoOpcion(metodoPagoSelect)}</div>
            <div><b>Efectivo:</b> S/ ${dinero(montoEfectivoInput.value)} · <b>Transferencia:</b> S/ ${dinero(document.getElementById('monto_transferencia').value)}</div>
            ${conTransferencia && archivoComprobante ? `<div><b>Comprobante de transferencia:</b> ${esc(archivoComprobante.name)}</div>` : ''}
          </div>`;

        Swal.fire({
            icon: 'question',
            title: 'Confirma la venta',
            html: htmlResumen,
            width: 720,
            showCancelButton: true,
            confirmButtonText: 'Confirmar venta',
            cancelButtonText: 'Volver a revisar',
            customClass: { popup: 'mi-popup-sw', container: 'mi-container-sw' }
        }).then(function (r) {
            if (!r.isConfirmed) return;
            overlay.style.display = 'flex';
            form.submit();
        });
    });


    function actualizarMontoTransferencia() {
      const totalVenta = parseFloat(ventaTotalSpan.textContent) || 0;
      const montoEfectivo = parseFloat(montoEfectivoInput.value) || 0;
      const montoTransferencia = Math.max(0, totalVenta - montoEfectivo);
      const metodo = metodoPagoSelect.options[metodoPagoSelect.selectedIndex].text.toLowerCase();
      errorSpan.style.display = 'none';

      montoTransferenciaInput.value = montoTransferencia.toFixed(2);

      if (metodo === 'efectivo/transferencia' && montoEfectivo >= totalVenta) {
            errorSpan.style.display = 'inline';
      }
    }
  
    window.agregarArticulo = function (id, tipo, codigo, marca, modelo, imagen, descuento, stock, precioVenta, utilidad, variante) {
      const nombre = `${tipo} ${marca} ${modelo}`;  // para los avisos
      // Producto con variantes: se agrega la variante elegida y su stock es el de esa variante
      const variantesProducto = VARIANTES[id] || [];
      let clave = String(id);
      let stockFinal = parseInt(stock);
      let etiqueta = '';
      let varianteId = null;
      if (variantesProducto.length) {
        if (!variante) {
          avisar('Elige la variante (color/talla) antes de agregar el producto.');
          return;
        }
        const elegida = variantesProducto.find(function (v) { return String(v.id) === String(variante); });
        if (!elegida) {
          avisar('La variante elegida no es válida.');
          return;
        }
        clave = `${id}-${elegida.id}`;
        stockFinal = elegida.stock;
        etiqueta = elegida.etiqueta;
        varianteId = elegida.id;
      }
      if (articulosSeleccionados[clave]) return;

      articulosSeleccionados[clave] = { prodId: id, varianteId: varianteId, nombre: nombre, etiqueta: etiqueta, cantidad: 1, precio: 0, descuento: descuento, stock: stockFinal };

      // El precio ya llega calculado con margen desde el backend (TblKardex.precio_venta)
      const precioFinal = parseFloat(precioVenta).toFixed(2);

      // El precio con IGV (el que usa el sistema) va en un campo oculto; en pantalla se ve sin IGV
      const fila = `
        <tr id="fila_${clave}">
          <td class="celda-tipo">
            <div class="d-flex align-items-center">
              <img src="${imagen}" alt="Foto" class="foto-mini me-2">
              <span>${tipo}${etiqueta ? `<br><small class="text-muted">${etiqueta}</small>` : ''}</span>
            </div>
          </td>
          <td>${codigo}</td>
          <td>${marca}</td>
          <td>${modelo}</td>
          <td><input type="number" class="form-control cantidad" value="1" min="1" max="${stockFinal}" step="1" id="cant_${clave}" required></td>
          <td>
            <input type="hidden" value="${precioFinal}" id="precio_${clave}">
            <span id="psin_${clave}">0.00</span>
          </td>
          <td><span id="total_${clave}">0.00</span></td>
          <td><button type="button" class="btn btn-danger btn-sm" onclick="eliminarArticulo('${clave}')"><i class="bx bx-x"></i></button></td>
        </tr>`;
      tablaArticulosBody.insertAdjacentHTML('beforeend', fila);
      // Sin variantes el producto se agrega una sola vez; con variantes se pueden sumar varias combinaciones
      if (!varianteId) document.querySelector(`#prod_${id} button`).disabled = true;

      actualizarSubtotal(clave);
    }

    $(document).on('input', '.cantidad', function () {
        const $input = $(this);
        const cantidad = parseInt($input.val());
        const max = parseInt($input.attr('max'));
        const id = $input.attr('id').split('_')[1];

        if (isNaN(cantidad) || cantidad < 1 || cantidad > max) {
            $input.addClass('is-invalid');
        } else {
            $input.removeClass('is-invalid');
        }

        actualizarSubtotal(id);
    });

    $(document).on('keydown', '.cantidad', function (e) {
        if (["e", "E", "+", "-", "."].includes(e.key)) {
            e.preventDefault();
        }
    });
  
    window.actualizarSubtotal = function (id) {
      const cantidad = parseFloat(document.getElementById(`cant_${id}`).value) || 0;
      const precio = parseFloat(document.getElementById(`precio_${id}`).value) || 0;
      const dcto = articulosSeleccionados[id].descuento || 0;
  
      const costo = cantidad * precio;
      const descuento = costo * (dcto / 100);
      const total = costo - descuento;
  
      // En pantalla: precio y total sin IGV (el sistema trabaja con el precio con IGV)
      const factorIgv = 1 + igvPorcentaje / 100;
      document.getElementById(`psin_${id}`).textContent = (precio / factorIgv).toFixed(2);
      document.getElementById(`total_${id}`).textContent = (total / factorIgv).toFixed(2);
  
      articulosSeleccionados[id].cantidad = cantidad;
      articulosSeleccionados[id].precio = precio;
      articulosSeleccionados[id].costo = costo;
      articulosSeleccionados[id].descuentoT = descuento;
      articulosSeleccionados[id].subtotal = total;
  
      actualizarTotales();
    }
  
    window.eliminarArticulo = function (clave) {
      const art = articulosSeleccionados[clave];
      delete articulosSeleccionados[clave];
      document.getElementById(`fila_${clave}`).remove();
      if (art && !art.varianteId) document.querySelector(`#prod_${art.prodId} button`).disabled = false;
      actualizarTotales();
    }
  
    function actualizarTotales() {
      let subtotal = 0; //incluye IGV
      for (const id in articulosSeleccionados) {
        subtotal += articulosSeleccionados[id].subtotal;
      }

      const subtotalOK = subtotal / (1 + (igvPorcentaje / 100));
      const igv = subtotalOK * (igvPorcentaje / 100);
      const total = subtotal;
  
      ventaSubtotalSpan.textContent = subtotalOK.toFixed(2);
      ventaIGVSpan.textContent = igv.toFixed(2);
      ventaTotalSpan.textContent = total.toFixed(2);

      document.getElementById('venta_subtotal').value = subtotalOK.toFixed(2);
      document.getElementById('venta_igv').value = igv.toFixed(2);
      document.getElementById('venta_total').value = total.toFixed(2);
  
      const metodo = metodoPagoSelect.options[metodoPagoSelect.selectedIndex].text.toLowerCase();
      if (metodo === 'efectivo') {
        montoEfectivoInput.value = total.toFixed(2);
      } else if (metodo === 'transferencia') {
        montoEfectivoInput.value = '0.00';
      }

      actualizarMontoTransferencia();
    }

    /*****  AGREGAR CLIENTE  ******/
    const btnAgregarCliente = document.getElementById('btnAgregarCliente');
    const modal = document.getElementById('modalCliente');
    const modalContent = document.getElementById('modalClienteContent');

    btnAgregarCliente.addEventListener('click', function () {
        const url = btnAgregarCliente.dataset.url;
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
            if (window.inicializarRegistroCliente) {
                window.inicializarRegistroCliente();
            }
        })
        .catch(() => {
            modalContent.innerHTML = '<p class="text-danger text-center p-3">Error al cargar el formulario.</p>';
        });
    });

    // Delegar el submit del formulario dentro del modal
    document.addEventListener('submit', function (e) {
        if (e.target && e.target.id === 'formRegistro') {
            e.preventDefault();
            const form = e.target;
            const formData = new FormData(form);
            const url = btnAgregarCliente.dataset.url;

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
                        title: 'Cliente registrado',
                        text: 'El cliente fue registrado correctamente',
                        timer: 2000,
                        showConfirmButton: false,
                        customClass: {
                            popup: 'mi-popup-sw',
                            container: 'mi-container-sw'
                        }
                    });
                    const modalInstance = bootstrap.Modal.getInstance(modal);
                    modalInstance.hide();
                    
                    // Aquí puedes actualizar el selector de clientes si deseas
                    // Por ejemplo, agregar el nuevo cliente al <select>
                    const selectCliente = document.getElementById('cliente');
                    const option = document.createElement('option');
                    option.value = data.cliente.id;
                    option.dataset.dni = data.cliente.documento || '';
                    option.text = (data.cliente.documento ? `${data.cliente.documento} - ${data.cliente.nombre}` : data.cliente.nombre).toUpperCase();
                    option.selected = true;
                    selectCliente.appendChild(option);
                    selectCliente.dispatchEvent(new Event('change'));   // actualiza el buscador por DNI

                } else {
                    modalContent.innerHTML = data.html;
                }
            })
            .catch(error => {
                // Ocultar el loading
                Swal.close();
                console.error('Error al guardar el cliente:', error);
                Swal.fire({
                    icon: 'error',
                    title: 'Error',
                    text: 'Hubo un problema al guardar el cliente.',
                    customClass: {
                        popup: 'mi-popup-sw',
                        container: 'mi-container-sw'
                    }
                });
            });
        }
    });    

});
  