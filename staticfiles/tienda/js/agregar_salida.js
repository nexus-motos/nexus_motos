  // Variantes activas de cada producto con su stock: { idProducto: [{id, color, talla, etiqueta, codigo, stock}] }
  const VARIANTES = JSON.parse((document.getElementById('variantes-data') || { textContent: '{}' }).textContent);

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

  // Variante elegida para un producto: null si no maneja variantes, false si aún no eligió ninguna
  function varianteElegida(prodId) {
    const select = document.getElementById(`varsel_${prodId}`);
    return select ? (select.value || false) : null;
  }

  $(document).ready(function() {
    // En el modal, los productos con variantes llevan un selector (COLOR / TALLA y su stock) junto al botón "+".
    // Se agrega antes de iniciar DataTables para que viaje con la fila.
    Object.keys(VARIANTES).forEach(function (prodId) {
      const fila = document.getElementById(`prod_${prodId}`);
      if (!fila) return;
      const celda = fila.querySelector('td:last-child');
      const select = document.createElement('select');
      select.className = 'form-select form-select-sm mb-1 sel-variante';
      select.id = `varsel_${prodId}`;
      select.add(new Option('Variante...', ''));
      VARIANTES[prodId].forEach(function (v) {
        const opcion = new Option(`${v.etiqueta} (${v.stock})`, v.id);
        if (v.stock <= 0) opcion.disabled = true;
        select.add(opcion);
      });
      celda.insertBefore(select, celda.firstChild);
    });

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

  });

  let articulosSeleccionados = {};

  // Una línea por producto, o por (producto, variante) si el producto maneja color/talla. La clave es "id" o "id-idVariante".
  function agregarArticulo(id, tipo, codigo, marca, modelo, imagen, stock, precioVigente, variante) {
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

    let precioVigFinal = parseFloat(precioVigente);
    precioVigFinal = precioVigFinal.toFixed(2);

    articulosSeleccionados[clave] = { prodId: id, varianteId: varianteId, nombre: nombre, etiqueta: etiqueta, cantidad: 1, precio: 0, subtotal: 0, stock: stockFinal, precioVig: precioVigFinal };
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
        <td><input type="number" class="form-control precio" value="0" min="0" max="${precioVigFinal}" step="0.01" id="precio_${clave}" required></td>
        <td><span id="sub_${clave}">0.00</span></td>
        <td><button type="button" class="btn btn-danger btn-sm" onclick="eliminarArticulo('${clave}')"><i class="bx bx-x"></i></button></td>
      </tr>`;
    document.querySelector("#tablaArticulos tbody").insertAdjacentHTML("beforeend", fila);
    // Sin variantes el producto se agrega una sola vez; con variantes se pueden sumar varias combinaciones
    if (!varianteId) document.querySelector(`#prod_${id} button`).disabled = true;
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

  $(document).on('input', '.precio', function () {
    const $input = $(this);
    const valor = $input.val();

    // Permitir solo hasta 2 decimales
    if (!/^\d*(\.\d{0,2})?$/.test(valor)) {
        $input.val(valor.slice(0, -1));  // eliminar el último carácter ingresado
        return;
    }

    const precio = parseFloat(valor);
    const max = parseFloat($input.attr('max'));
    const id = $input.attr('id').split('_')[1];

    if (isNaN(precio) || precio < 0 || precio >= max) {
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

  function actualizarSubtotal(id) {
    let cant = parseFloat(document.getElementById(`cant_${id}`).value) || 0;
    let precio = parseFloat(document.getElementById(`precio_${id}`).value) || 0;
    let subtotal = cant * precio;
    document.getElementById(`sub_${id}`).innerText = subtotal.toFixed(2);
    Object.assign(articulosSeleccionados[id], {
        cantidad: cant,
        precio: precio,
        subtotal: subtotal
    });
    calcularTotal();
  }

  function calcularTotal() {
    let subtotal = 0;
    for (let id in articulosSeleccionados) {
      subtotal += articulosSeleccionados[id].subtotal;
    }
  
    const igvInput = document.getElementById("salida_igv");
    const igvPercent = parseFloat(igvInput.value) || 0;

    // Los precios son sin IGV: el subtotal es la suma directa y el IGV se le suma
    const subtotalOK = subtotal;
    const igvMonto = subtotalOK * (igvPercent / 100);
    const total = subtotalOK + igvMonto;
  
    document.getElementById("subtotalSalida").innerText = subtotalOK.toFixed(2);
    document.getElementById("igvValorSalida").innerText = igvPercent.toFixed(2);
    document.getElementById("igvSalida").innerText = igvMonto.toFixed(2);
    document.getElementById("totalSalida").innerText = total.toFixed(2);
  }

  function eliminarArticulo(clave) {
    const art = articulosSeleccionados[clave];
    delete articulosSeleccionados[clave];
    document.getElementById(`fila_${clave}`).remove();
    if (art && !art.varianteId) document.querySelector(`#prod_${art.prodId} button`).disabled = false;
    calcularTotal();
  }

  document.getElementById("formSalida").addEventListener("submit", function(e) {
    e.preventDefault();
  
    if (Object.keys(articulosSeleccionados).length === 0) {
      avisar("Debe agregar al menos un producto.");
      return;
    }
  
    for (let id in articulosSeleccionados) {
      const art = articulosSeleccionados[id];
      const inputCantidad = document.getElementById(`cant_${id}`);
      const inputPrecio = document.getElementById(`precio_${id}`);
      
      if (art.cantidad <= 0) {
        avisar("La cantidad debe ser mayor a cero.");
        return;
      }

      if (art.precio < 0) {
        avisar("El precio debe ser mayor o igual a cero.");
        return;
      }

      // VALIDACIÓN DE STOCK
      if (art.cantidad > art.stock) {
        avisar(`La cantidad de ${art.nombre}${art.etiqueta ? ' ' + art.etiqueta : ''} supera el stock disponible (${art.stock}).`);
        inputCantidad.classList.add('is-invalid'); // Marca el input en rojo
        return;
      } else {
        inputCantidad.classList.remove('is-invalid');
      }

      // VALIDACIÓN DE PRECIO
      if (parseFloat(art.precio) < 0 || (parseFloat(art.precio) >= parseFloat(art.precioVig))) {
        avisar(`El precio de ${art.nombre}${art.etiqueta ? ' ' + art.etiqueta : ''} es menor que cero o supera el precio vigente (${art.precioVig}).`);
        inputPrecio.classList.add('is-invalid'); // Marca el input en rojo
        return;
      } else {
        inputPrecio.classList.remove('is-invalid');
      }
    }
  
    const inputHidden = document.createElement("input");
    inputHidden.type = "hidden";
    inputHidden.name = "articulos";
    // El precio se digita SIN IGV; el sistema lo registra con IGV (redondeado a 2 decimales)
    const factorIgv = 1 + (parseFloat(document.getElementById("salida_igv").value) || 0) / 100;
    inputHidden.value = JSON.stringify(
      Object.entries(articulosSeleccionados).map(([clave, datos]) => {
        const precioCon = Math.round(datos.precio * factorIgv * 100) / 100;
        return {
          id: parseInt(datos.prodId),
          variante_id: datos.varianteId,
          cantidad: datos.cantidad,
          precio: precioCon,
          subtotal: Math.round(datos.cantidad * precioCon * 100) / 100,
        };
      })
    );
  
    // También pasar subtotal, monto_igv y total como inputs ocultos
    const inputSubtotal = document.createElement("input");
    inputSubtotal.type = "hidden";
    inputSubtotal.name = "subtotal_salida";
    inputSubtotal.value = parseFloat(document.getElementById("subtotalSalida").innerText);

    const inputMontoIgv = document.createElement("input");
    inputMontoIgv.type = "hidden";
    inputMontoIgv.name = "montoIgv_salida";
    inputMontoIgv.value = parseFloat(document.getElementById("igvSalida").innerText);
  
    const inputTotal = document.createElement("input");
    inputTotal.type = "hidden";
    inputTotal.name = "total_salida";
    inputTotal.value = parseFloat(document.getElementById("totalSalida").innerText);
  
    this.appendChild(inputHidden);
    this.appendChild(inputSubtotal);
    this.appendChild(inputMontoIgv);
    this.appendChild(inputTotal);
  
    this.submit();
  });