$(document).ready(function () {
    // Filtro de estado: activo / inactivo / todos (vale para las dos tablas)
    let filtroEstado = 'activo';
    const TABLAS = ['empleados-table', 'clientes-table'];
    $.fn.dataTable.ext.search.push(function (settings, data, dataIndex) {
        if (!TABLAS.includes(settings.nTable.id) || filtroEstado === 'todos') return true;
        const activo = settings.aoData[dataIndex].nTr.dataset.estado === '1';
        return filtroEstado === 'activo' ? activo : !activo;
    });

    // Empleados y clientes van en tablas separadas; las dos con el mismo orden (nombre y apellido paterno)
    const opciones = {
        responsive: true,
        pageLength: 10,
        lengthMenu: [10, 25, 50, 100],
        order: [[2, 'asc'], [3, 'asc'], ],
    };
    const tablas = {
        empleados: $('#empleados-table').DataTable(opciones),
        clientes: $('#clientes-table').DataTable(opciones),
    };

    $('#usuarios-tabs .nav-link').on('click', function () {
        $('#usuarios-tabs .nav-link').removeClass('active');
        $(this).addClass('active');
        filtroEstado = $(this).data('filtro');
        tablas.empleados.draw();
        tablas.clientes.draw();
    });

    // Pestañas Empleados | Clientes. Se recuerda en la URL (#clientes) para volver a la misma tras recargar
    function mostrarGrupo(grupo) {
        $('#grupos-tabs .nav-link').removeClass('active')
            .filter(function () { return $(this).data('grupo') === grupo; }).addClass('active');
        $('#grupo-empleados').toggleClass('d-none', grupo !== 'empleados');
        $('#grupo-clientes').toggleClass('d-none', grupo !== 'clientes');
        // Una tabla oculta calcula mal sus columnas: se reajusta al mostrarla
        tablas[grupo].columns.adjust().draw();
    }
    $('#grupos-tabs .nav-link').on('click', function () {
        const grupo = $(this).data('grupo');
        window.history.replaceState(null, '', '#' + grupo);
        mostrarGrupo(grupo);
    });
    if (window.location.hash === '#clientes') mostrarGrupo('clientes');

    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const swalClases = { popup: 'mi-popup-sw', container: 'mi-container-sw' };

    // Delegado: las filas paginadas por DataTables no están todas en el DOM
    $('#empleados-table tbody, #clientes-table tbody').on('click', '.toggle-estado', function (e) {
        e.preventDefault();

        const id = this.getAttribute('data-usuario-id');
        const nombre = this.getAttribute('data-usuario-nombre');
        const estado = this.getAttribute('data-usuario-estado') === 'True';

        const mensaje = estado
            ? `¿Deseas desactivar al usuario "${nombre}"? No podrá iniciar sesión.`
            : `¿Deseas activar al usuario "${nombre}"?`;

        Swal.fire({
            title: '¿Confirmar cambio de estado?',
            text: mensaje,
            icon: 'question',
            showCancelButton: true,
            confirmButtonText: 'Sí, confirmar',
            cancelButtonText: 'Cancelar',
            reverseButtons: true,
            allowOutsideClick: false,
            customClass: swalClases
        }).then((result) => {
            if (!result.isConfirmed) return;

            Swal.fire({
                title: 'Procesando...',
                text: 'Por favor espera',
                allowOutsideClick: false,
                allowEscapeKey: false,
                customClass: swalClases,
                didOpen: () => { Swal.showLoading(); }
            });

            fetch(`/cambiar_estado_usuario/${id}/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken,
                    'Content-Type': 'application/json'
                }
            })
            .then(response => {
                // El servidor responde con un mensaje legible también cuando rechaza el cambio
                return response.json().catch(() => ({})).then(data => {
                    if (!response.ok) throw new Error(data.message || 'Error en la respuesta');
                    return data;
                });
            })
            .then(data => {
                Swal.close();
                Swal.fire({
                    title: 'Éxito',
                    text: data.message,
                    icon: 'success',
                    confirmButtonText: 'OK',
                    customClass: swalClases
                }).then(() => {
                    window.location.reload();
                });
            })
            .catch((error) => {
                Swal.close();
                Swal.fire({
                    title: 'Error',
                    text: error.message && error.message !== 'Error en la respuesta'
                        ? error.message
                        : 'Ocurrió un problema al cambiar el estado.',
                    icon: 'error',
                    confirmButtonText: 'Cerrar',
                    customClass: swalClases
                });
            });
        });
    });
});
