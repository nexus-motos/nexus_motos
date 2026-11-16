// Exportar / imprimir en un solo archivo todas las tablas ".tabla-mov" del reporte.
// Se arma una tabla oculta combinada (columna "Producto" + las columnas de cada tabla)
// y los botones Excel / CSV / PDF / Imprimir disparan los botones de DataTables sobre ella.
let tablaExportar = null;

function prepararExportacion() {
    const contenedor = document.getElementById('export_oculto');
    if (tablaExportar) {
        tablaExportar.destroy();
        tablaExportar = null;
    }
    contenedor.innerHTML = '';

    const tablas = document.querySelectorAll('#tabla_resultado .tabla-mov');
    if (!tablas.length) return;

    const limpiar = (celda) => celda.innerText.replace(/\s*\n\s*/g, ' ').trim();

    let cabecera = '';
    tablas[0].querySelectorAll('thead th').forEach(th => { cabecera += `<th>${th.textContent}</th>`; });

    let cuerpo = '';
    tablas.forEach(tabla => {
        const producto = tabla.previousElementSibling.textContent.trim();
        tabla.querySelectorAll('tbody tr').forEach(fila => {
            if (fila.querySelector('td.dataTables_empty')) return;
            cuerpo += `<tr><td>${producto}</td>`;
            fila.querySelectorAll('td').forEach(td => { cuerpo += `<td>${limpiar(td)}</td>`; });
            cuerpo += '</tr>';
        });
    });

    contenedor.innerHTML = `<table id="tabla_exportar"><thead><tr><th>Producto</th>${cabecera}</tr></thead><tbody>${cuerpo}</tbody></table>`;

    const titulo = document.title.replace(/^\s*-\s*/, '') || 'Reporte';
    tablaExportar = $('#tabla_exportar').DataTable({
        paging: false,
        searching: false,
        ordering: false,
        info: false,
        dom: 'B',
        buttons: [
            { extend: 'excelHtml5', title: titulo },
            { extend: 'csvHtml5', title: titulo },
            { extend: 'pdfHtml5', title: titulo, orientation: 'landscape', pageSize: 'A4' },
            { extend: 'print', title: titulo },
        ],
    });
}

document.addEventListener('DOMContentLoaded', function () {
    const acciones = { excel: 0, csv: 1, pdf: 2, imprimir: 3 };
    document.querySelectorAll('[data-exportar]').forEach(el => {
        el.addEventListener('click', function (e) {
            e.preventDefault();
            if (!tablaExportar) return alert('No hay datos para exportar. Realiza una búsqueda primero.');
            tablaExportar.button(acciones[this.dataset.exportar]).trigger();
        });
    });
});
