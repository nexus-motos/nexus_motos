const swiper = new Swiper(".mySwiper", {
  slidesPerView: 1,
  spaceBetween: 15,
  pagination: {
    el: ".swiper-pagination",
    clickable: true,
  },
  navigation: {
    nextEl: ".swiper-button-next",
    prevEl: ".swiper-button-prev",
  },
  breakpoints: {
    576: { slidesPerView: 2 },
    768: { slidesPerView: 3 },
    992: { slidesPerView: 4 },
  },
});

// ---- Variantes (color / talla) ----
// VARIANTES: [{id, color, talla, stock, en_carrito, disponible}]. Vacío si el producto no maneja variantes.
const VARIANTES = JSON.parse((document.getElementById('variantes-data') || { textContent: '[]' }).textContent);
const conVariantes = VARIANTES.length > 0;
const botonesColor = Array.from(document.querySelectorAll('.btn-color'));
const botonesTalla = Array.from(document.querySelectorAll('.btn-talla'));
const usaColor = botonesColor.length > 0;
const usaTalla = botonesTalla.length > 0;

let colorSeleccionado = null;
let tallaSeleccionada = null;
let varianteActual = null;   // la combinación elegida, o null si falta elegir alguna característica
let stockDisponible = parseInt(document.getElementById("spanStockActual")?.dataset.stockDisponible || 0, 10) || 0;

const btnAumentar = document.getElementById('btn-aumentar');
const btnDisminuir = document.getElementById('btn-disminuir');
const inputCantidad = document.getElementById('cantidad');
const btnAgregarCar = document.getElementById('btn-agregar-carrito');
const alertAgregarCarrito = document.getElementById('alert-agregar-carrito');
const spanStockActual = document.getElementById('spanStockActual');

function buscarVariante(color, talla) {
  return VARIANTES.find(function (v) {
    return v.color === (usaColor ? color : '') && v.talla === (usaTalla ? talla : '');
  }) || null;
}

// Qué falta elegir, para el mensaje ("Seleccione color y talla", "Seleccione una talla"...)
function textoFaltante() {
  const faltaColor = usaColor && !colorSeleccionado;
  const faltaTalla = usaTalla && !tallaSeleccionada;
  if (faltaColor && faltaTalla) return 'Seleccione color y talla';
  if (faltaColor) return 'Seleccione un color';
  return 'Seleccione una talla';
}

// Un botón se muestra tachado si no queda stock de él combinado con la otra elección ya hecha,
// y se deshabilita solo si no queda stock de ninguna combinación que lo incluya (agotado del todo).
function actualizarBotonesVariantes() {
  botonesColor.forEach(function (boton) {
    const enAlguna = VARIANTES.some(function (v) { return v.color === boton.dataset.color && v.disponible > 0; });
    const enActual = VARIANTES.some(function (v) {
      return v.color === boton.dataset.color && (!usaTalla || !tallaSeleccionada || v.talla === tallaSeleccionada) && v.disponible > 0;
    });
    boton.disabled = !enAlguna && !boton.classList.contains('active');
    boton.classList.toggle('agotado', !enActual);
  });
  botonesTalla.forEach(function (boton) {
    const enAlguna = VARIANTES.some(function (v) { return v.talla === boton.dataset.talla && v.disponible > 0; });
    const enActual = VARIANTES.some(function (v) {
      return v.talla === boton.dataset.talla && (!usaColor || !colorSeleccionado || v.color === colorSeleccionado) && v.disponible > 0;
    });
    boton.disabled = !enAlguna && !boton.classList.contains('active');
    boton.classList.toggle('agotado', !enActual);
  });
}

function actualizarUIStock() {
  const totalEnCarrito = parseInt(btnAgregarCar.dataset.enCarrito || 0, 10);

  // Con variantes y sin la combinación completa elegida
  if (conVariantes && !varianteActual) {
    spanStockActual.innerText = textoFaltante();
    inputCantidad.value = 0;
    btnAumentar.disabled = true;
    btnDisminuir.disabled = true;
    btnAgregarCar.disabled = true;
    alertAgregarCarrito.innerText = '';
    return;
  }

  if (stockDisponible <= 0) {
    spanStockActual.innerText = `Agotado`;
    inputCantidad.value = 0;
    btnAumentar.disabled = true;
    btnDisminuir.disabled = true;
    btnAgregarCar.disabled = true;

    if (totalEnCarrito > 0) {
      alertAgregarCarrito.innerHTML = `<i class="bx bx-error-circle text-warning"></i> ${totalEnCarrito} disponibles en tu carrito`;
    }
  } else {
    spanStockActual.innerText = `${stockDisponible} disponibles`;
    inputCantidad.value = 1;
    btnDisminuir.disabled = true;
    btnAumentar.disabled = stockDisponible <= 1;
    btnAgregarCar.disabled = false;
    alertAgregarCarrito.innerText = '';
  }
}

function actualizarBotones(cantidad) {
  btnDisminuir.disabled = cantidad <= 1;
  btnAumentar.disabled = cantidad >= stockDisponible;
}

btnAumentar.addEventListener('click', function () {
  let cantidad = parseInt(inputCantidad.value, 10);
  if (cantidad < stockDisponible) {
    cantidad++;
    inputCantidad.value = cantidad;
    actualizarBotones(cantidad);
  }
});

btnDisminuir.addEventListener('click', function () {
  let cantidad = parseInt(inputCantidad.value, 10);
  if (cantidad > 1) {
    cantidad--;
    inputCantidad.value = cantidad;
    actualizarBotones(cantidad);
  }
});

function agregarACarrito(prodId, variante, cantidad) {
  btnAgregarCar.disabled = true;
  btnAgregarCar.innerHTML = `
    <span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
    Agregando...
  `;

  const prodMarca = document.getElementById("prodMarca").value;
  const prodTipo = document.getElementById("prodTipo").value;
  const prodModelo = document.getElementById("prodModelo").value;
  const prodPrecio = document.getElementById("prodPrecio").value;

  fetch('/catalogo/accesorio/agregar-a-carrito/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': CSRF_TOKEN
    },
    body: JSON.stringify({
      prod_id: prodId,
      prod_marca: prodMarca,
      prod_tipo: prodTipo,
      prod_modelo: prodModelo,
      prod_precio: prodPrecio,
      stock_actual: stockDisponible,
      variante_id: variante ? variante.id : null,
      cantidad: cantidad
    })
  })
  .then(res => res.json())
  .then(data => {
    if (data.success) {
      // 1️⃣ Actualizar el stock disponible antes de mostrar el modal
      stockDisponible -= cantidad;
      spanStockActual.dataset.stockDisponible = stockDisponible;

      // 2️⃣ Recordar cuántas unidades de esta combinación hay ya en el carrito
      if (variante) {
        variante.disponible = stockDisponible;
        variante.en_carrito += cantidad;
        btnAgregarCar.dataset.enCarrito = variante.en_carrito;
        actualizarBotonesVariantes();
      } else {
        const enCarrito = parseInt(btnAgregarCar.dataset.enCarrito || 0, 10) + cantidad;
        btnAgregarCar.dataset.enCarrito = enCarrito;
      }

      mostrarModalConfirmacion(data.producto);
      actualizarCantidadCarrito(data.total_items);
      actualizarUIStock();
    } else {
      alertAgregarCarrito.innerHTML = `<i class="bx bx-error-circle text-warning"></i> ${data.mensaje}`;
    }
  })
  .finally(() => {
    //btnAgregarCar.disabled = false;
    btnAgregarCar.innerHTML = 'Agregar a carrito';
  });
}

function actualizarCantidadCarrito(total) {
  document.getElementById('contador-carrito').innerText = total;
}

function mostrarModalConfirmacion(producto) {
  const { codigo, marca, modelo, precio, imagen, stock, cantidad, color, talla } = producto;
  let descripcion = `${codigo} ${marca} ${modelo}`;
  if (color) descripcion += `, ${color}`;
  if (talla) descripcion += `, ${talla}`;

  const precioFormateado = `S/. ${parseFloat(precio || 0).toFixed(2)}`;

  document.getElementById('prodConfImagen').src = imagen;   // URL de la foto, la arma el servidor (producto.url_miniatura)
  document.getElementById('prodConfMarca').textContent = marca;
  document.getElementById('prodConfDescrip').textContent = descripcion;
  document.getElementById('prodConfPrecio').textContent = precioFormateado;
  document.getElementById('prodConfCant').value = cantidad;
  document.getElementById('prodConfStock').textContent = stockDisponible > 0
    ? `Máximo ${stockDisponible} unidades.`
    : `Has alcanzado la cantidad máxima para este producto.`;

  new bootstrap.Modal(document.getElementById('modalConfirmacion')).show();
}

// Elegir (o quitar) un color o una talla: se resuelve la combinación y se actualiza el stock mostrado
// Deja elegida una combinación: marca sus botones y actualiza stock y cantidad (siempre hay una elegida)
function aplicarVariante(v) {
  colorSeleccionado = usaColor ? v.color : null;
  tallaSeleccionada = usaTalla ? v.talla : null;
  botonesColor.forEach(function (b) { b.classList.toggle('active', b.dataset.color === colorSeleccionado); });
  botonesTalla.forEach(function (b) { b.classList.toggle('active', b.dataset.talla === tallaSeleccionada); });

  varianteActual = v;
  stockDisponible = v.disponible;
  btnAgregarCar.dataset.enCarrito = v.en_carrito;

  actualizarBotonesVariantes();
  actualizarUIStock();
}

// Elegir un color o una talla: si con la otra elección no hay stock, se cambia ésta a la primera que tenga
function elegirOpcion(boton, esColor) {
  const valor = esColor ? boton.dataset.color : boton.dataset.talla;
  if (valor === (esColor ? colorSeleccionado : tallaSeleccionada)) return;

  const delValor = VARIANTES.filter(function (v) { return (esColor ? v.color : v.talla) === valor; });
  const otra = esColor ? tallaSeleccionada : colorSeleccionado;
  const claveOtra = esColor ? 'talla' : 'color';
  const elegida = delValor.find(function (v) { return (!otra || v[claveOtra] === otra) && v.disponible > 0; })
    || delValor.find(function (v) { return v.disponible > 0; })
    || delValor.find(function (v) { return !otra || v[claveOtra] === otra; })
    || delValor[0];
  if (elegida) aplicarVariante(elegida);
}

// Combinación inicial: la primera con stock (o la primera de todas si todo está agotado)
function elegirVarianteInicial() {
  const inicial = VARIANTES.find(function (v) { return v.disponible > 0; }) || VARIANTES[0];
  if (inicial) aplicarVariante(inicial);
}

botonesColor.forEach(function (boton) {
  boton.addEventListener('click', function () { elegirOpcion(this, true); });
});
botonesTalla.forEach(function (boton) {
  boton.addEventListener('click', function () { elegirOpcion(this, false); });
});

btnAgregarCar.addEventListener('click', function () {
  alertAgregarCarrito.innerText = '';
  const prodId = this.dataset.prodId;
  const cantidad = parseInt(inputCantidad.value, 10);

  if (conVariantes && !varianteActual) {
    alertAgregarCarrito.innerHTML = `<i class="bx bx-error-circle text-warning"></i> ${textoFaltante()}`;
    return;
  }
  if (stockDisponible <= 0) {
    alertAgregarCarrito.innerHTML = `<i class="bx bx-error-circle text-warning"></i> Stock insuficiente`;
    return;
  }
  agregarACarrito(prodId, varianteActual, cantidad);
});

document.addEventListener('DOMContentLoaded', function () {
  if (conVariantes) elegirVarianteInicial();
  else actualizarUIStock();
});
