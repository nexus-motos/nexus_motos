document.addEventListener('DOMContentLoaded', function () {
    const csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const inputValor = document.getElementById('sm-valor');
    const chkTodos = document.getElementById('sm-chk-todos');
    const radioGlobal = document.getElementById('sm-alcance-glob');
    const radioInd = document.getElementById('sm-alcance-ind');
    const btn = document.getElementById('sm-btn-guardar');
    const tabla = $('#stock-table').DataTable({
        pageLength: 25,
        columnDefs: [{ orderable: false, targets: 0 }]
    });

    // Las tablas se inicializan con una pestaña oculta: reajustar anchos al mostrarla
    document.addEventListener('shown.bs.tab', function () {
        $.fn.dataTable.tables({ visible: true, api: true }).columns.adjust();
    });

    const alcance = () => document.querySelector('input[name=sm-alcance]:checked').value;
    const idsSeleccionados = () => tabla.$('.sm-chk-fila:checked').toArray().map(c => parseInt(c.value));

    // Entero >= 0 y <= 9999 (vacío = sin valor)
    function valorEntero() {
        const txt = inputValor.value.trim();
        if (!/^\d+$/.test(txt)) return null;
        const v = parseInt(txt, 10);
        return v <= 9999 ? v : null;
    }

    function validar() {
        const invalido = inputValor.value.trim() !== '' && valorEntero() === null;
        inputValor.classList.toggle('is-invalid', invalido);
        return !invalido;
    }

    function pintarNuevo() {
        const v = valorEntero();
        tabla.rows().nodes().toArray().forEach(tr => {
            tr.querySelector('.sm-nuevo').textContent = v === null ? '-' : v;
        });
    }

    inputValor.addEventListener('input', function () {
        validar();
        pintarNuevo();
    });

    function marcarTodos(valor) {
        tabla.$('.sm-chk-fila').each(function () { this.checked = valor; });
        chkTodos.checked = valor;
    }

    radioGlobal.addEventListener('change', function () { if (radioGlobal.checked) marcarTodos(true); });
    radioInd.addEventListener('change', function () { if (radioInd.checked) marcarTodos(false); });

    chkTodos.addEventListener('change', function () {
        marcarTodos(chkTodos.checked);
        (chkTodos.checked ? radioGlobal : radioInd).checked = true;
    });

    // Marcar un registro a mano pasa a "cambios seleccionados"
    $('#stock-table tbody').on('change', '.sm-chk-fila', function () {
        radioInd.checked = true;
        chkTodos.checked = false;
    });

    btn.addEventListener('click', function () {
        const valor = valorEntero();
        if (valor === null) {
            inputValor.classList.add('is-invalid');
            Swal.fire({ icon: 'error', title: 'Ingrese un stock mínimo válido (entero entre 0 y 9999).' });
            return;
        }
        const global = alcance() === 'global';
        const ids = global ? [] : idsSeleccionados();
        if (!global && ids.length === 0) {
            Swal.fire({ icon: 'info', title: 'Seleccione al menos un producto.' });
            return;
        }
        const texto = global
            ? 'Se actualizará el stock mínimo de TODOS los productos a ' + valor + '.'
            : 'Se actualizará el stock mínimo de ' + ids.length + ' producto(s) a ' + valor + '.';

        Swal.fire({
            icon: global ? 'warning' : 'question',
            title: global ? 'Actualización masiva' : 'Confirmar actualización',
            text: texto,
            showCancelButton: true,
            confirmButtonText: 'Sí, aplicar',
            cancelButtonText: 'Cancelar'
        }).then(r => {
            if (!r.isConfirmed) return;
            fetch(window.VARIABLES_URLS.actualizar, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
                body: JSON.stringify({
                    variable: 'stock_minimo',
                    alcance: alcance(),
                    valor: valor,
                    producto_ids: ids,
                    confirmar_global: global
                })
            }).then(resp => resp.json().then(d => ({ ok: resp.ok, data: d }))).then(res => {
                if (res.ok) {
                    Swal.fire({ icon: 'success', title: res.data.message }).then(() => location.reload());
                } else {
                    Swal.fire({ icon: 'error', title: res.data.message || 'Error al actualizar.' });
                }
            });
        });
    });
});
