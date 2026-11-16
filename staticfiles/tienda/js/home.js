const fmtSoles = (v) => (Number(v || 0)).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const textColor = '#474849';
const gridColor = 'rgba(148,163,184,.2)';

const palette = {
  azul: '#2563eb',
  verde: '#10b981',
  ambar: '#f59e0b',
};

let chartVentasUtilidad = null;

async function fetchJSON(url) {
  const r = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
  if (!r.ok) { const t = await r.text(); throw new Error(t || r.statusText); }
  return await r.json();
}

function pintarDelta(elId, varPct) {
  const el = document.getElementById(elId);
  const signo = varPct > 0 ? '▲' : varPct < 0 ? '▼' : '—';
  el.textContent = `${signo} ${Math.abs(varPct).toFixed(1)}% vs. período anterior`;
  el.classList.remove('up', 'down');
  if (varPct > 0) el.classList.add('up');
  else if (varPct < 0) el.classList.add('down');
}

function pintarMiniLista(elId, items, { criticoSiZero = false, sufijo = '' } = {}) {
  const ul = document.getElementById(elId);
  ul.innerHTML = '';
  if (!items.length) {
    ul.innerHTML = '<li class="dash-empty">Sin datos en el rango seleccionado.</li>';
    return;
  }
  items.forEach((it) => {
    const esCritico = criticoSiZero && it.cantidad === 0;
    const li = document.createElement('li');
    li.className = 'dash-mini-item' + (esCritico ? ' critico' : '');
    li.innerHTML = `
      <div class="dash-mini-item-top">
        <span class="nombre">${it.nombre}</span>
        <span class="valor">${it.cantidad}${sufijo}</span>
      </div>
      <div class="dash-minibar-track"><div class="dash-minibar-fill" style="width:${it.pct}%"></div></div>
    `;
    ul.appendChild(li);
  });
}

function pintarCriticos(detalle) {
  const ul = document.getElementById('listaCriticos');
  ul.innerHTML = '';
  if (!detalle.length) {
    ul.innerHTML = '<li class="dash-empty">Sin productos agotados o por agotar.</li>';
    return;
  }
  detalle.forEach((it) => {
    const pct = it.minimo > 0 ? Math.min(100, Math.round((it.stock / it.minimo) * 100)) : 0;
    const li = document.createElement('li');
    li.className = 'dash-mini-item critico';
    li.innerHTML = `
      <div class="dash-mini-item-top">
        <span class="nombre">${it.nombre}</span>
        <span class="valor">${it.stock} / ${it.minimo}</span>
      </div>
      <div class="dash-minibar-track"><div class="dash-minibar-fill" style="width:${pct}%"></div></div>
    `;
    ul.appendChild(li);
  });
}

async function cargarEstado() {
  try {
    const state = await fetchJSON('/api/dashboard/state/');
    document.getElementById('estAgotado').textContent = state.counts.agotado;
    document.getElementById('estPorAgotar').textContent = state.counts.por_agotar;
    document.getElementById('estOk').textContent = state.counts.ok;
    pintarCriticos(state.detalle);
  } catch (err) {
    console.error(err);
  }
}

async function aplicarFiltro(start, end) {
  const btnAplicar = document.getElementById('btnAplicar');
  const spinner = document.getElementById('spinner');
  const actInicial = document.getElementById('actInicial');
  spinner.classList.remove('d-none');
  btnAplicar.disabled = true;
  actInicial.textContent = 'Actualizando...';
  try {
    const url = new URL('/api/dashboard/summary/', window.location.origin);
    url.searchParams.set('start', start);
    url.searchParams.set('end', end);
    const data = await fetchJSON(url);

    document.getElementById('kpiVentasMonto').textContent = fmtSoles(data.kpis.ventas.monto);
    document.getElementById('kpiVentasCantidad').textContent = data.kpis.ventas.cantidad;
    pintarDelta('kpiVentasDelta', data.kpis.ventas.var_pct);

    // Compras y utilidad solo llegan a los cargos que ven costos (Administrador y Compras): los demás reciben solo ventas
    const verCostos = Boolean(data.kpis.utilidad && data.kpis.compras);
    if (verCostos) {
      document.getElementById('kpiUtilidadMonto').textContent = fmtSoles(data.kpis.utilidad.monto);
      pintarDelta('kpiUtilidadDelta', data.kpis.utilidad.var_pct);

      document.getElementById('kpiComprasMonto').textContent = fmtSoles(data.kpis.compras.monto);
      pintarDelta('kpiComprasDelta', data.kpis.compras.var_pct);
    }

    const porPeriodo = data.serie.granularidad === 'mes' ? 'por mes' : 'por día';
    document.getElementById('tituloGrafico').textContent =
      (verCostos ? 'Ventas y utilidad ' : 'Ventas ') + porPeriodo;

    const datasets = [
      {
        type: 'bar',
        label: 'Ventas (S/)',
        data: data.serie.ventas,
        backgroundColor: palette.azul,
        yAxisID: 'y',
        order: 2,
      },
    ];
    const scales = {
      x: { ticks: { color: textColor }, grid: { color: gridColor } },
      y: { position: 'left', ticks: { color: textColor }, grid: { color: gridColor }, beginAtZero: true },
    };
    if (verCostos) {
      datasets.push({
        type: 'line',
        label: 'Utilidad (S/)',
        data: data.serie.utilidad,
        borderColor: palette.verde,
        backgroundColor: palette.verde,
        borderWidth: 2.5,
        tension: 0.35,
        pointRadius: 3,
        yAxisID: 'y1',
        order: 1,
      });
      scales.y1 = { position: 'right', ticks: { color: textColor }, grid: { display: false }, beginAtZero: true };
    }

    if (chartVentasUtilidad) chartVentasUtilidad.destroy();
    chartVentasUtilidad = new Chart(document.getElementById('chartVentasUtilidad'), {
      data: { labels: data.serie.labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: textColor } } },
        scales,
      },
    });

    pintarMiniLista('topProductos', data.top_productos);
    pintarMiniLista('ventasPorTipo', data.ventas_por_tipo);

    document.getElementById('canalTienda').textContent = data.canal.tienda;
    document.getElementById('canalOnline').textContent = data.canal.online;
    document.getElementById('canalBarraOnline').style.width = data.canal.pct_online + '%';

    const e = data.entregas_online;
    document.getElementById('entregasOnline').textContent = `${e.pendiente} de ${e.total} pendientes`;
  } catch (err) {
    console.error(err);
    alert('Error al aplicar filtro: ' + err.message);
  } finally {
    spinner.classList.add('d-none');
    btnAplicar.disabled = false;
    actInicial.textContent = 'Actualizado';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const fStart = document.getElementById('fStart');
  const fEnd = document.getElementById('fEnd');
  const btnAplicar = document.getElementById('btnAplicar');

  btnAplicar.addEventListener('click', () => {
    const s = fStart.value;
    const e = fEnd.value;
    if (!s || !e) return alert('Seleccione ambas fechas.');
    if (e < s) return alert('La fecha fin no puede ser menor que la fecha inicio.');
    aplicarFiltro(s, e);
  });

  cargarEstado();
  aplicarFiltro(fStart.value, fEnd.value);
});
