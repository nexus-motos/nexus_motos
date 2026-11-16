// Ventana de confirmación antes de guardar: se activa en los formularios con data-confirmar="<pregunta>".
// El evento submit solo llega aquí si el navegador ya validó los campos obligatorios; si el servidor
// devuelve errores, la página se vuelve a mostrar y se pregunta de nuevo al reenviar.
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('form[data-confirmar]').forEach(function (formulario) {
        let confirmado = false;

        formulario.addEventListener('submit', function (e) {
            if (confirmado) return;   // ya aceptó: deja que se envíe
            e.preventDefault();

            Swal.fire({
                title: '¿Confirmar?',
                text: formulario.dataset.confirmar,
                icon: 'question',
                showCancelButton: true,
                confirmButtonText: 'Sí, guardar',
                cancelButtonText: 'Cancelar',
                reverseButtons: true,
            }).then(function (resultado) {
                if (!resultado.isConfirmed) return;
                confirmado = true;
                formulario.submit();
            });
        });
    });
});
