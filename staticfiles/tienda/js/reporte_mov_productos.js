const getCookie = (name) => {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

// Texto en formato "Capital": primera letra de cada palabra en mayúscula, el resto en minúscula
const capital = (t) => String(t || '').toLowerCase().replace(/(^|\s)\S/g, (c) => c.toUpperCase());

const spinner = document.getElementById('spinner');
const btnBuscar = document.getElementById('btnBuscar');

btnBuscar.addEventListener('click', function(e) {
    e.preventDefault();
    const fd = new FormData();
    fd.append('fecha_inicio', document.getElementById('fecha_inicio').value);
    fd.append('fecha_fin', document.getElementById('fecha_fin').value);
    fd.append('producto_id', document.getElementById('producto_id').value);

    const url = this.dataset.url;

    spinner.classList.remove("d-none");
    btnBuscar.disabled = true;

    fetch(url, {
        method: 'POST',
        headers: { 'X-CSRFToken': getCookie('csrftoken') },
        body: fd
    })
    .then(res => res.json())
    .then(json => {
        let html = '';
        const totales = { ent_motos: 0, sal_motos: 0, ent_acc: 0, sal_acc: 0 };
        json.data.forEach(item => {
            html += `<h5 class="mov-producto-titulo">${item.producto}</h5>`;
            html += `<table class="table tabla-mov">
                        <thead>
                          <tr>
                            <th>Fecha / Tipo</th><th>Producto</th><th>Cambio de stock</th><th>Antes / después</th>
                            <th>Referencia</th><th>Precio</th><th>Num. documento</th>
                          </tr>
                        </thead><tbody>`;
            item.movimientos.forEach(m => {
                const esEntrada = m.tipo_mov === 'ENTRADA';
                const clase = esEntrada ? 'entrada' : 'salida';
                const esMoto = m.grupo === 'MOTOCICLETA';
                const unidades = Math.abs(m.cambio);
                if (esEntrada) totales[esMoto ? 'ent_motos' : 'ent_acc'] += unidades;
                else totales[esMoto ? 'sal_motos' : 'sal_acc'] += unidades;

                html += `<tr>
                    <td><span class="mov-badge ${clase}">${esEntrada ? 'Entrada' : 'Salida'}</span>
                        <div class="mov-fecha">${m.fecha_mov}</div></td>
                    <td><span class="mov-prod-tipo">${capital(m.producto_tipo)}</span><span class="mov-sub">${capital(m.producto_marca)} ${m.producto_modelo}</span></td>
                    <td><span class="mov-cambio ${clase}">${m.cambio > 0 ? '+' : ''}${m.cambio}</span>
                        <span class="mov-sub">Cambio de stock</span></td>
                    <td><span class="mov-saldo">${m.saldo_antes} → ${m.saldo}</span>
                        <span class="mov-sub">Antes / después</span></td>
                    <td><span class="mov-referencia">${m.referencia}</span>
                        <span class="mov-sub">${capital(m.usuario)}</span></td>
                    <td><span class="mov-monto">S/ ${m.total}</span>
                        <span class="mov-tipo-doc ${clase}">${esEntrada ? 'Compra' : 'Venta'}</span></td>
                    <td><span class="mov-numdoc">${m.num_doc}</span>
                        <span class="mov-sub">Num. documento</span></td>
                </tr>`;
            });
            html += `</tbody></table>`;
        });

        document.getElementById('tabla_resultado').innerHTML = html;
        document.getElementById('kpi_ent_motos').textContent = totales.ent_motos;
        document.getElementById('kpi_sal_motos').textContent = totales.sal_motos;
        document.getElementById('kpi_ent_acc').textContent = totales.ent_acc;
        document.getElementById('kpi_sal_acc').textContent = totales.sal_acc;

        document.querySelectorAll('.tabla-mov').forEach(table => {
            $(table).DataTable({
                dom: 'frtip',
                paging: false,
                searching: true,
                ordering: false
            });
        });
        prepararExportacion();
    })
    .catch(error => {
        console.error("Error al buscar mov. productos:", error);
    })
    .finally(() => {
        spinner.classList.add("d-none");
        btnBuscar.disabled = false;
    });
});
btnBuscar.click();
