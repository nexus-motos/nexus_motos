// Etiqueta de disponibilidad según el stock del almacén
function etiquetaStock(stock) {
  if (stock <= 0) return '<span class="stock-etiqueta stock-agotado">Agotado</span>';
  if (stock <= 3) return `<span class="stock-etiqueta stock-bajo">¡Últimas ${stock}!</span>`;
  return '';
}

const rango = document.getElementById("precioRange");
const etiqueta = document.getElementById("precioLabel");

function actualizarBarra() {
    const min = parseInt(rango.min);
    const max = parseInt(rango.max);
    const val = parseInt(rango.value);
    const percent = ((val - min) / (max - min)) * 100;

    rango.style.background = `linear-gradient(to right, #0d6efd 0%, #0d6efd ${percent}%, #ddd ${percent}%, #ddd 100%)`;
    etiqueta.textContent = `Hasta: S/ ${val}`;
}

function obtenerFiltros() {
  const filtros = {};
  document.querySelectorAll('.filtro:checked').forEach(input => {
    if (!filtros[input.name]) filtros[input.name] = [];
    filtros[input.name].push(input.value);
  });
  filtros['precio_max'] = document.getElementById('precioRange').value;
  return filtros;
}

function construirURL(baseURL, filtros) {
  const params = new URLSearchParams();
  for (const key in filtros) {
    if (Array.isArray(filtros[key])) {
      filtros[key].forEach(v => params.append(key, v));
    } else {
      params.append(key, filtros[key]);
    }
  }
  return `${baseURL}?${params.toString()}`;
}

function cargarProductos() {
  const filtros = obtenerFiltros();
  const url = construirURL(URL_BUSQUEDA, filtros); // URL_BUSQUEDA viene desde el HTML

  const contenedor = document.getElementById("resultados");
  contenedor.innerHTML = `<div class="d-flex justify-content-center align-items-center">
                            <div class="spinner-grow catalogo-spinner" role="status">
                                 <span class="visually-hidden">Loading...</span>
                            </div>
                        </div>`;

  fetch(url)
    .then(res => {
      if (!res.ok) throw new Error("Error al cargar productos");
      return res.json();
    })
    .then(data => {
      contenedor.innerHTML = "";

      if (data.productos.length === 0) {
        contenedor.innerHTML = "<div class='resultados-estado'><i class='bx bx-search-alt'></i>No encontramos accesorios con esos filtros. Prueba quitando alguno.</div>";
        return;
      }

      data.productos.forEach(p => {
        contenedor.innerHTML += `
          <div class="col-6 col-md-4 col-xl-3 mb-4">
            <div class="card producto-card h-100 ${p.stock <= 0 ? 'agotado' : ''}" onclick="location.href='${URL_DETALLE_A.replace("0", p.id)}'">
              <div class="producto-img">
                ${etiquetaStock(p.stock)}
                <img src="${p.imagen}" class="card-img-top img-producto" alt="${p.modelo}" loading="lazy">
              </div>
              <div class="card-body d-flex flex-column">
                <span class="producto-marca">${p.marca}</span>
                <h5 class="producto-modelo">${p.modelo}</h5>
                ${p.colores.length ? `<p class="producto-dato"><i class="bx bx-palette"></i> ${p.colores.join(', ')}</p>` : ''}
                <div class="mt-auto d-flex justify-content-between align-items-end">
                  <p class="producto-precio">S/ ${p.precio.toLocaleString()}</p>
                  <span class="producto-ver">Ver más <i class="bx bx-right-arrow-alt"></i></span>
                </div>
              </div>
            </div>
          </div>
        `;
      });
    })
    .catch(err => {
      console.error("Error de fetch:", err);
      contenedor.innerHTML = "<div class='alert alert-danger'>Error al cargar productos.</div>";
    });
}

window.addEventListener("DOMContentLoaded", () => {
  actualizarBarra(); // Al cargar
  cargarProductos(); // Ejecutar al cargar la página

  // Escuchar cambios en filtros
  document.querySelectorAll('.filtro').forEach(input => {
    input.addEventListener('change', cargarProductos);
  });

  
  rango.addEventListener("input", () => {
    actualizarBarra();
    cargarProductos();
  });  

  document.querySelectorAll('.btn-toggle-filter').forEach(btn => {
      btn.addEventListener('click', function () {
          const icon = btn.querySelector('.toggle-icon');
          const isExpanded = btn.getAttribute('aria-expanded') === 'true';
          icon.textContent = isExpanded ? '-' : '+';
      });
  });

  document.getElementById("btnLimpiarFiltros").addEventListener("click", function () {
      // Limpiar todos los checkboxes
      document.querySelectorAll('.filtro').forEach(input => {
          input.checked = false;
      });

      // Resetear el input range
      const range = document.getElementById("precioRange");
      const max = parseInt(range.max);
      range.value = max;
      range.dispatchEvent(new Event("input")); // actualiza barra visual y productos
  });

});