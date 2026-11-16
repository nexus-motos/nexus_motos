$(document).ready(function () {
    // Filtro de pestañas: activo / inactivo / todos
    let filtroEstado = 'activo';
    $.fn.dataTable.ext.search.push(function (settings, data, dataIndex) {
        if (settings.nTable.id !== 'proveedores-table' || filtroEstado === 'todos') return true;
        const activo = settings.aoData[dataIndex].nTr.dataset.estado === '1';
        return filtroEstado === 'activo' ? activo : !activo;
    });

    const tabla = $('#proveedores-table').DataTable({
        responsive: true,
        pageLength: 10,
        lengthMenu: [10, 25, 50, 100],
        order: [[0, 'asc'], ],
    });

    $('#proveedores-tabs .nav-link').on('click', function () {
        $('#proveedores-tabs .nav-link').removeClass('active');
        $(this).addClass('active');
        filtroEstado = $(this).data('filtro');
        tabla.draw();
    });

    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const swalClases = { popup: 'mi-popup-sw', container: 'mi-container-sw' };

    // Delegado: las filas paginadas por DataTables no están todas en el DOM
    $('#proveedores-table tbody').on('click', '.toggle-estado', function (e) {
        e.preventDefault();

        const id = this.getAttribute('data-proveedor-id');
        const nombre = this.getAttribute('data-proveedor-nombre');
        const estado = this.getAttribute('data-proveedor-estado') === 'True';

        const mensaje = estado
            ? `¿Deseas desactivar al proveedor "${nombre}"?`
            : `¿Deseas activar al proveedor "${nombre}"?`;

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

            fetch(`/cambiar_estado_proveedor/${id}/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken,
                    'Content-Type': 'application/json'
                }
            })
            .then(response => {
                if (!response.ok) throw new Error('Error en la respuesta');
                return response.json();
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
            .catch(() => {
                Swal.close();
                Swal.fire({
                    title: 'Error',
                    text: 'Ocurrió un problema al cambiar el estado.',
                    icon: 'error',
                    confirmButtonText: 'Cerrar',
                    customClass: swalClases
                });
            });
        });
    });
});
