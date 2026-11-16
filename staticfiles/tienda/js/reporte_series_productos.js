// Texto en formato "Capital": primera letra de cada palabra en mayúscula, el resto en minúscula
const capital = (t) => String(t || '').toLowerCase().replace(/(^|\s)\S/g, (c) => c.toUpperCase());

$(document).ready(function () {
    $('#btnBuscar').on('click', function () {
        const fecha_inicio = $('#fecha_inicio').val();
        const fecha_fin = $('#fecha_fin').val();
        const producto_id = $('#producto_id').val();

        $('#spinner').removeClass("d-none");
        $('#btnBuscar').prop("disabled", true);

        $.ajax({
            url: '/buscar_series_productos/',
            type: 'POST',
            headers: { "X-CSRFToken": $('input[name="csrfmiddlewaretoken"]').val() },
            data: { fecha_inicio, fecha_fin, producto_id },
            success: function (res) {
                // Agrupa las series bajo la fila separadora de cada producto
                const grupos = [];
                res.datos.forEach(d => {
                    if (d.separador) grupos.push({ titulo: d.producto, series: [] });
                    else grupos[grupos.length - 1].series.push(d);
                });

                let disponibles = 0;
                let extraidas = 0;
                let html = '';
                grupos.forEach(g => {
                    html += `<h5 class="mov-producto-titulo">${g.titulo}</h5>`;
                    html += `<table class="table tabla-mov">
                                <thead>
                                  <tr>
                                    <th>Situación / Fecha</th><th>Producto</th><th>N° de chasis</th><th>N° motor</th>
                                    <th>Tipo doc. entrada</th><th>N° doc. entrada</th>
                                    <th>Tipo doc. salida</th><th>N° doc. salida</th>
                                  </tr>
                                </thead><tbody>`;
                    g.series.forEach(s => {
                        const disponible = s.situacion == 1;
                        if (disponible) disponibles++; else extraidas++;
                        const clase = disponible ? 'entrada' : 'salida';
                        html += `<tr>
                            <td><span class="mov-badge ${clase}">${disponible ? 'Disponible' : 'Extraído'}</span>
                                <div class="mov-fecha">${s.fecha_sit}</div></td>
                            <td><span class="mov-prod-tipo">${capital(s.producto_tipo)}</span>
                                <span class="mov-sub">${capital(s.producto_detalle)}</span></td>
                            <td><span class="mov-numdoc">${s.serie}</span><span class="mov-sub">N° de chasis</span></td>
                            <td><span class="mov-numdoc">${s.nro_motor}</span><span class="mov-sub">N° motor</span></td>
                            <td><span class="mov-numdoc">${s.tipo_doc_entrada}</span><span class="mov-sub">Tipo doc. entrada</span></td>
                            <td><span class="mov-numdoc">${s.num_doc_entrada}</span><span class="mov-sub">N° doc. entrada</span></td>
                            <td><span class="mov-numdoc">${s.tipo_doc_salida || '-'}</span><span class="mov-sub">Tipo doc. salida</span></td>
                            <td><span class="mov-numdoc">${s.num_doc_salida || '-'}</span><span class="mov-sub">N° doc. salida</span></td>
                        </tr>`;
                    });
                    html += `</tbody></table>`;
                });

                $('#tabla_resultado').html(html);
                $('#kpi_disponibles').text(disponibles);
                $('#kpi_extraidas').text(extraidas);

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
