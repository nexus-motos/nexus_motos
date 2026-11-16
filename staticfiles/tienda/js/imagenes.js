// Configuración → Imágenes: subir, ordenar, activar/ocultar, editar texto/enlace y eliminar banners del carrusel.
// Tras cada cambio la página se recarga para mostrar el estado real.
document.addEventListener('DOMContentLoaded', function () {
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const swalClases = { popup: 'mi-popup-sw', container: 'mi-container-sw' };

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
    function recargar() { window.location.reload(); }
    function exito(mensaje) {
        return Swal.fire({ title: 'Éxito', text: mensaje, icon: 'success', confirmButtonText: 'OK', customClass: swalClases }).then(recargar);
    }
    function error(mensaje) {
        Swal.fire({ title: 'Error', text: mensaje, icon: 'error', confirmButtonText: 'Cerrar', customClass: swalClases });
    }
    function urlDe(clave, id) { return window.IMAGENES_URLS[clave].replace('/0/', '/' + id + '/'); }

    // ---- Subir ----
    const form = document.getElementById('form-subir');
    const aviso = document.getElementById('error-subir');
    const boton = document.getElementById('btn-subir');
    form.addEventListener('submit', function (e) {
        e.preventDefault();
        aviso.textContent = '';
        boton.disabled = true;
        boton.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Subiendo...';
        llamar(form.dataset.url, new FormData(form))
            .then(function (respuesta) { exito(respuesta.message); })
            .catch(function (fallo) {
                aviso.textContent = fallo.message;
                boton.disabled = false;
                boton.innerHTML = '<i class="bx bx-upload"></i> Subir';
            });
    });

    // ---- Acciones por fila ----
    document.querySelectorAll('tr[data-id]').forEach(function (fila) {
        const id = fila.dataset.id;

        fila.querySelectorAll('.btn-mover').forEach(function (b) {
            b.addEventListener('click', function () {
                const datos = new FormData();
                datos.append('direccion', b.dataset.direccion);
                llamar(urlDe('mover', id), datos).then(recargar).catch(function (f) { error(f.message); });
            });
        });

        fila.querySelector('.toggle-estado').addEventListener('change', function () {
            llamar(urlDe('estado', id), new FormData()).then(recargar).catch(function (f) { error(f.message); recargar(); });
        });

        fila.querySelector('.btn-guardar').addEventListener('click', function () {
            const datos = new FormData();
            datos.append('alt', fila.querySelector('.campo-alt').value);
            datos.append('enlace', fila.querySelector('.campo-enlace').value);
            llamar(urlDe('editar', id), datos).then(function (r) { exito(r.message); }).catch(function (f) { error(f.message); });
        });

        fila.querySelector('.btn-eliminar').addEventListener('click', function () {
            Swal.fire({
                title: '¿Eliminar esta imagen?', text: 'Se borra del carrusel y no se puede recuperar.', icon: 'warning',
                showCancelButton: true, confirmButtonText: 'Sí, eliminar', cancelButtonText: 'Cancelar', customClass: swalClases
            }).then(function (r) {
                if (!r.isConfirmed) return;
                llamar(urlDe('eliminar', id), new FormData()).then(function (resp) { exito(resp.message); }).catch(function (f) { error(f.message); });
            });
        });
    });
});
