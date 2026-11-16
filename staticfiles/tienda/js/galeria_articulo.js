// Editar artículo → Galería de fotos: subir (varias a la vez), ordenar y eliminar. Cada acción se guarda al instante y la página se recarga.
document.addEventListener('DOMContentLoaded', function () {
    const galeria = document.getElementById('galeria-articulo');
    if (!galeria) return;

    const csrfToken = galeria.querySelector('[name=csrfmiddlewaretoken]').value;
    const swalClases = { popup: 'mi-popup-sw', container: 'mi-container-sw' };
    const maxFotos = parseInt(galeria.dataset.max, 10);
    const totalFotos = parseInt(galeria.dataset.total, 10);
    const archivos = document.getElementById('galeria-archivos');
    const botonSubir = document.getElementById('btn-galeria-subir');
    const aviso = document.getElementById('galeria-error');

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
        return Swal.fire({ title: 'Listo', text: mensaje, icon: 'success', confirmButtonText: 'OK', customClass: swalClases }).then(recargar);
    }
    function error(mensaje) {
        Swal.fire({ title: 'Error', text: mensaje, icon: 'error', confirmButtonText: 'Cerrar', customClass: swalClases });
    }
    function urlDe(plantilla, id) { return plantilla.replace('/0/', '/' + id + '/'); }

    // ---- Subir ----
    botonSubir.addEventListener('click', function () {
        aviso.textContent = '';
        if (!archivos.files.length) {
            aviso.textContent = 'Elige al menos una imagen.';
            return;
        }
        if (totalFotos + archivos.files.length > maxFotos) {
            aviso.textContent = `Solo caben ${maxFotos - totalFotos} foto(s) más (máximo ${maxFotos}).`;
            return;
        }
        const datos = new FormData();
        Array.from(archivos.files).forEach(function (archivo) { datos.append('imagenes', archivo); });

        botonSubir.disabled = true;
        botonSubir.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Subiendo...';
        llamar(galeria.dataset.urlSubir, datos)
            .then(function (respuesta) { exito(respuesta.message); })
            .catch(function (fallo) {
                aviso.textContent = fallo.message;
                botonSubir.disabled = false;
                botonSubir.innerHTML = '<i class="bx bx-upload"></i> Subir';
            });
    });

    // ---- Acciones por foto ----
    galeria.querySelectorAll('[data-id]').forEach(function (tarjeta) {
        const id = tarjeta.dataset.id;

        tarjeta.querySelectorAll('.btn-galeria-mover').forEach(function (boton) {
            boton.addEventListener('click', function () {
                const datos = new FormData();
                datos.append('direccion', boton.dataset.direccion);
                llamar(urlDe(galeria.dataset.urlMover, id), datos).then(recargar).catch(function (f) { error(f.message); });
            });
        });

        tarjeta.querySelector('.btn-galeria-eliminar').addEventListener('click', function () {
            Swal.fire({
                title: '¿Eliminar esta foto?', text: 'Se borra de la galería y no se puede recuperar.', icon: 'warning',
                showCancelButton: true, confirmButtonText: 'Sí, eliminar', cancelButtonText: 'Cancelar', customClass: swalClases
            }).then(function (r) {
                if (!r.isConfirmed) return;
                llamar(urlDe(galeria.dataset.urlEliminar, id), new FormData())
                    .then(function (resp) { exito(resp.message); })
                    .catch(function (f) { error(f.message); });
            });
        });
    });
});
