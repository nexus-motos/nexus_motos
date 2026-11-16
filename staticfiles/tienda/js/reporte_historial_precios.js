$(document).ready(function () {
    $('#btnBuscar').on('click', function () {
        const fecha_inicio = $('#fecha_inicio').val();
        const fecha_fin = $('#fecha_fin').val();
        const producto_id = $('#producto_id').val();

        $('#spinner').removeClass("d-none");
        $('#btnBuscar').prop("disabled", true);

        $.ajax({
            url: '/buscar_historial_precios/',
            type: 'POST',
            headers: { "X-CSRFToken": $('input[name="csrfmiddlewaretoken"]').val() },
            data: { fecha_inicio, fecha_fin, producto_id },
            success: function (res) {
                // Agrupa los periodos bajo la fila separadora de cada producto
                const grupos = [];
                res.datos.forEach(d => {
                    if (d.separador) grupos.push({ titulo: d.producto, periodos: [] });
                    else grupos[grupos.length - 1].periodos.push(d);
                });

                let html = '';
                grupos.forEach(g => {
                    html += `<h5 class="mov-producto-titulo">${g.titulo}</h5>`;
                    html += `<table class="table tabla-mov">
                                <thead>
                                  <tr>
                                    <th>Fecha inicio</th><th>Fecha fin</th><th>Costo</th>
                                    <th>Margen ganancia %</th><th>Stock</th><th>Precio venta</th>
                                  </tr>
                                </thead><tbody>`;
                    g.periodos.forEach(p => {
                        const vigente = p.fecha_fin === 'Vigente';
                        const sinStock = p.precio_venta === 'Sin stock';
                        const clasePrecio = sinStock ? 'sin-stock' : (vigente ? 'vigente' : 'anterior');
                        html += `<tr>
                            <td><span class="mov-numdoc">${p.fecha_inicio}</span><span class="mov-sub">Fecha inicio</span></td>
                            <td>${vigente
                                ? '<span class="mov-vigente">Vigente</span>'
                                : `<span class="mov-numdoc">${p.fecha_fin}</span>`}<span class="mov-sub">Fecha fin</span></td>
                            <td><span class="mov-numdoc">${p.costo}</span><span class="mov-sub">Costo</span></td>
                            <td><span class="mov-numdoc">${p.margen}</span><span class="mov-sub">Margen ganancia %</span></td>
                            <td><span class="mov-numdoc">${p.stock}</span><span class="mov-sub">Stock</span></td>
                            <td><span class="mov-precio ${clasePrecio}">${p.precio_venta}</span><span class="mov-sub">Precio venta</span></td>
                        </tr>`;
                    });
                    html += `</tbody></table>`;
                });

                $('#tabla_resultado').html(html);

                document.querySelectorAll('.tabla-mov').forEach(table => {
                    $(table).DataTable({
                        dom: 'frtip',
                        paging: false,
                        searching: true,
                        ordering: false
                    });
                });
                prepararExportacion();
            },
            error: function (err) {
                alert('Ocurrió un error al buscar.');
                console.log(err);
            }
        })
        .always(function () {
            $('#spinner').addClass("d-none");
            $('#btnBuscar').prop("disabled", false);
        });
    });

    $('#btnBuscar').click();
});
