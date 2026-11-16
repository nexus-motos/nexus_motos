document.addEventListener('DOMContentLoaded', function () {
    const csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const form = document.getElementById('variables-form');
    const minimo = parseFloat(form.dataset.minimo);
    const inputMargen = document.getElementById('margen');
    const chkMenor = document.getElementById('permitir-menor');
    const chkMkt = document.getElementById('usar-redondeo');
    const chkTodos = document.getElementById('chk-todos');
    const btn = document.getElementById('btn-aplicar');
    const tabla = $('#variables-table').DataTable({
        pageLength: 25,
        columnDefs: [{ orderable: false, targets: 0 }]
    });
    let timer = null;

    const post = (url, body) => fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        body: JSON.stringify(body)
    }).then(r => r.json().then(d => ({ ok: r.ok, data: d })));

    const alcance = () => document.querySelector('input[name=alcance]:checked').value;
    const idsSeleccionados = () => tabla.$('.chk-fila:checked').toArray().map(c => parseInt(c.value));
    const todosIds = () => tabla.rows().nodes().toArray().map(r => parseInt(r.dataset.id));

    function margenBajoMinimo() {
        const v = parseFloat(inputMargen.value);
        return !isNaN(v) && v < minimo && !chkMenor.checked;
    }

    function validar() {
        const bajo = margenBajoMinimo();
        inputMargen.classList.toggle('is-invalid', bajo);
        btn.disabled = bajo;
        return !bajo;
    }

    let preview = {};

    function pintarPreview() {
        const mkt = chkMkt.checked;
        tabla.rows().nodes().toArray().forEach(tr => {
            const d = preview[tr.dataset.id];
            const celdaNuevo = tr.querySelector('.c-nuevo');
            const celdaMargen = tr.querySelector('.c-margen');
            if (!d) {
                celdaNuevo.textContent = '-';
                celdaMargen.textContent = '-';
                return;
            }
            const precio = mkt ? d.precio_redondeado : d.precio;
            const margen = mkt ? d.margen_redondeado : d.margen;
            const utilidad = mkt ? d.utilidad_redondeado : d.utilidad;
            celdaNuevo.innerHTML = '<div class="rounded border border-success px-2 py-1" style="background:#f2fff2">' +
                '<strong>S/ ' + precio + '</strong><br><small>Inc. IGV</small><br>' +
                '<small class="text-primary">Utilidad S/ ' + utilidad + ' (' + parseFloat(margen) + '%)</small></div>';
            celdaMargen.textContent = parseFloat(margen) + '%';
        });
    }

    function actualizarPreview() {
        const margen = parseFloat(inputMargen.value);
        if (isNaN(margen) || margen <= 0 || margen >= 100) {
            preview = {};
            pintarPreview();
            return;
        }
        post(window.VARIABLES_URLS.preview, { margen: margen, producto_ids: todosIds() }).then(res => {
            if (!res.ok) return;
            preview = res.data.datos;
            pintarPreview();
        });
    }

    inputMargen.addEventListener('input', function () {
        validar();
        clearTimeout(timer);
        timer = setTimeout(actualizarPreview, 400);
    });

    chkMkt.addEventListener('change', pintarPreview);

    chkMenor.addEventListener('change', function () {
        if (chkMenor.checked) {
            Swal.fire({
                icon: 'warning',
                title: 'Desbloquear utilidad menor a ' + minimo + '%',
                text: 'Está permitiendo una utilidad inferior al mínimo recomendado de ' + minimo + '%.',
                showCancelButton: true,
                confirmButtonText: 'Sí, desbloquear',
                cancelButtonText: 'Cancelar'
            }).then(r => {
                if (!r.isConfirmed) chkMenor.checked = false;
                validar();
            });
        } else {
            validar();
        }
    });

    const radioGlobal = document.getElementById('alcance-glob');
    const radioInd = document.getElementById('alcance-ind');

    function marcarTodos(valor) {
        tabla.$('.chk-fila').each(function () { this.checked = valor; });
        chkTodos.checked = valor;
    }

    radioGlobal.addEventListener('change', function () { if (radioGlobal.checked) marcarTodos(true); });
    radioInd.addEventListener('change', function () { if (radioInd.checked) marcarTodos(false); });

    chkTodos.addEventListener('change', function () {
        marcarTodos(chkTodos.checked);
        (chkTodos.checked ? radioGlobal : radioInd).checked = true;
    });

    // Marcar un registro a mano pasa a "cambios seleccionados"
    $('#variables-table tbody').on('change', '.chk-fila', function () {
        radioInd.checked = true;
        chkTodos.checked = false;
    });

    btn.addEventListener('click', function () {
        if (!validar()) return;
        const margen = parseFloat(inputMargen.value);
        if (isNaN(margen) || margen <= 0 || margen >= 100) {
            Swal.fire({ icon: 'error', title: 'Ingrese una utilidad válida (entre 0 y 100).' });
            return;
        }
        const global = alcance() === 'global';
        const ids = global ? [] : idsSeleccionados();
        if (!global && ids.length === 0) {
            Swal.fire({ icon: 'info', title: 'Seleccione al menos un producto.' });
            return;
        }
        const bajo = margen < minimo;
        let texto = global
            ? 'Se actualizará la utilidad de TODOS los productos a ' + margen + '%.'
            : 'Se actualizará la utilidad de ' + ids.length + ' producto(s) a ' + margen + '%.';
        if (chkMkt.checked) texto += ' Se ajustará la utilidad para que el precio termine en centavos múltiplo de 10.';
        if (bajo) texto += ' ATENCIÓN: la utilidad es menor a ' + minimo + '%.';

        Swal.fire({
            icon: global || bajo ? 'warning' : 'question',
            title: global ? 'Actualización global' : 'Confirmar actualización',
            text: texto,
            showCancelButton: true,
            confirmButtonText: 'Sí, aplicar',
            cancelButtonText: 'Cancelar'
        }).then(r => {
            if (!r.isConfirmed) return;
            post(window.VARIABLES_URLS.actualizar, {
                variable: 'utilidad',
                alcance: alcance(),
                margen: margen,
                producto_ids: ids,
                usar_redondeo: chkMkt.checked,
                permitir_menor: chkMenor.checked,
                confirmar_global: global
            }).then(res => {
                if (res.ok) {
                    Swal.fire({ icon: 'success', title: res.data.message }).then(() => location.reload());
                } else {
                    Swal.fire({ icon: 'error', title: res.data.message || 'Error al actualizar.' });
                }
            });
        });
    });
});
