// Pestañas de listas configurables en Variables (Colores, Tallas, Tipos, Marcas, Categorías): agregar, activar/desactivar
// y ordenar (tallas). Tras cada cambio la página se recarga y vuelve a la misma pestaña (#colores, #tallas...).
document.addEventListener('DOMContentLoaded', function () {
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const swalClases = { popup: 'mi-popup-sw', container: 'mi-container-sw' };

    // Abrir la pestaña indicada en la URL
    const ancla = window.location.hash.replace('#', '');
    const botonInicial = ancla && document.querySelector(`#variables-tabs [data-ancla="${ancla}"]`);
    if (botonInicial) bootstrap.Tab.getOrCreateInstance(botonInicial).show();

    function pestanaActual() {
        const activa = document.querySelector('#variables-tabs .nav-link.active');
        return activa ? activa.dataset.ancla : '';
    }
    function recargar() {
        const ancla = pestanaActual();
        if (ancla) window.location.hash = ancla;
        window.location.reload();
    }

    // Respuesta del servidor con su mensaje legible, también cuando rechaza la petición
    function llamar(url, datos) {
        return fetch(url, { method: 'POST', headers: { 'X-CSRFToken': csrfToken }, body: datos })
            .then(function (respuesta) {
                return respuesta.json().catch(function () { return {}; }).then(function (json) {
                    if (!respuesta.ok) throw new Error(json.message || 'Ocurrió un problema.');
                    return json;
                });
            });
    }
    function exito(mensaje) {
        return Swal.fire({ title: 'Éxito', text: mensaje, icon: 'success', confirmButtonText: 'OK', customClass: swalClases }).then(recargar);
    }
    function error(mensaje) {
        Swal.fire({ title: 'Error', text: mensaje, icon: 'error', confirmButtonText: 'Cerrar', customClass: swalClases });
    }

    // ---- Agregar una opción ----
    document.querySelectorAll('.form-opcion').forEach(function (form) {
        const campo = form.querySelector('[name=nombre]');
        const aviso = form.querySelector('.error-opcion');

        // Mayúsculas mientras se escribe
        campo.addEventListener('input', function () {
            campo.value = campo.value.toUpperCase();
            aviso.textContent = '';
        });

        form.addEventListener('submit', function (e) {
            e.preventDefault();
            aviso.textContent = '';
            llamar(`/listas/${form.dataset.lista}/agregar/`, new FormData(form))
                .then(function (respuesta) { exito(respuesta.message); })
                .catch(function (fallo) { aviso.textContent = fallo.message; });
        });
    });

    // ---- Activar / desactivar ----
    document.querySelectorAll('.toggle-estado').forEach(function (interruptor) {
        interruptor.addEventListener('click', function (e) {
            e.preventDefault();
            const nombre = interruptor.dataset.nombre;
            const activo = interruptor.dataset.estado === 'True';
            const productos = parseInt(interruptor.dataset.productos, 10) || 0;

            let texto = activo
                ? `¿Deseas desactivar "${nombre}"? Ya no se podrá elegir en productos nuevos.`
                : `¿Deseas activar "${nombre}"?`;
            if (activo && interruptor.dataset.lista === 'TIPO') {
                texto += ' Sus marcas tampoco se ofrecerán.';
            }
            if (activo && productos > 0) {
                texto += ` Los ${productos} producto(s) que ya lo usan lo conservan.`;
            }

            Swal.fire({
                title: '¿Confirmar cambio de estado?',
                text: texto,
                icon: 'question',
                showCancelButton: true,
                confirmButtonText: 'Sí, confirmar',
                cancelButtonText: 'Cancelar',
                reverseButtons: true,
                allowOutsideClick: false,
                customClass: swalClases
            }).then(function (resultado) {
                if (!resultado.isConfirmed) return;
                llamar(`/listas/opcion/${interruptor.dataset.id}/estado/`)
                    .then(function (respuesta) { exito(respuesta.message); })
                    .catch(function (fallo) { error(fallo.message); });
            });
        });
    });

    // ---- Ordenar (tallas) ----
    document.querySelectorAll('.mover-opcion').forEach(function (boton) {
        boton.addEventListener('click', function () {
            const datos = new FormData();
            datos.append('direccion', boton.dataset.direccion);
            llamar(`/listas/opcion/${boton.dataset.id}/mover/`, datos)
                .then(recargar)
                .catch(function (fallo) { error(fallo.message); });
        });
    });
});
