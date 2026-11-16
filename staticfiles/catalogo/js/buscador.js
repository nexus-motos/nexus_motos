// Buscador del encabezado: sugerencias mientras se escribe. Enter abre la primera coincidencia.
(function () {
  const form = document.getElementById('buscador');
  if (!form) return;

  const input = document.getElementById('buscador-input');
  const caja = document.getElementById('buscador-resultados');
  const urlBusqueda = form.dataset.url;
  let temporizador = null;
  let peticion = 0;

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function mostrar(html) {
    caja.innerHTML = html;
    caja.hidden = false;
  }

  function ocultar() {
    caja.hidden = true;
  }

  function buscar() {
    const q = input.value.trim();
    if (q.length < 2) return ocultar();

    const id = ++peticion;
    fetch(`${urlBusqueda}?q=${encodeURIComponent(q)}`)
      .then(r => r.json())
      .then(data => {
        if (id !== peticion) return; // llegó una respuesta más vieja
        if (!data.resultados.length) {
          return mostrar('<div class="buscador-vacio">No encontramos productos con ese nombre.</div>');
        }
        mostrar(data.resultados.map(p => `
          <a class="buscador-item" href="${esc(p.url)}">
            <img src="${esc(p.imagen)}" alt="">
            <span class="buscador-datos">
              <small>${esc(p.grupo)} · ${esc(p.marca)}</small>
              <strong>${esc(p.modelo)}</strong>
            </span>
            <span class="buscador-precio">S/ ${Number(p.precio).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
          </a>`).join(''));
      })
      .catch(() => ocultar());
  }

  input.addEventListener('input', () => {
    clearTimeout(temporizador);
    temporizador = setTimeout(buscar, 250);
  });
  input.addEventListener('focus', () => { if (caja.innerHTML) caja.hidden = false; });
  input.addEventListener('keydown', e => { if (e.key === 'Escape') { ocultar(); input.blur(); } });
  form.addEventListener('submit', e => {
    e.preventDefault();
    const primero = caja.querySelector('.buscador-item');
    if (primero) location.href = primero.href;
  });
  document.addEventListener('click', e => { if (!form.contains(e.target)) ocultar(); });
})();
