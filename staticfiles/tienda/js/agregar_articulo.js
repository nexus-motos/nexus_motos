document.addEventListener('DOMContentLoaded', function () {
    // Ficha técnica según el grupo del producto: solo se muestra la que corresponde
    const tipoSelect = document.getElementById('id_prod_grupo');
    const grupos = {
        MOTOCICLETA: document.getElementById('ficha-moto'),
        ACCESORIO: document.getElementById('ficha-accesorio'),
    };

    // Tipo (junto al Grupo): en motos se muestra fijo "MOTOCICLETA"; en accesorios se elige de la lista
    const tipoMoto = document.getElementById('tipo-moto');
    const tipoAccesorio = document.getElementById('tipo-accesorio');

    function mostrarFicha() {
        Object.entries(grupos).forEach(([tipo, grupo]) => {
            const activo = tipoSelect.value === tipo;
            grupo.classList.toggle('d-none', !activo);
            // Los campos del grupo oculto se deshabilitan: no se validan ni se envían
            grupo.querySelectorAll('input, select, textarea').forEach(campo => { campo.disabled = !activo; });
        });
        const accesorio = tipoSelect.value === 'ACCESORIO';
        tipoMoto.classList.toggle('d-none', tipoSelect.value !== 'MOTOCICLETA');
        if (tipoAccesorio) {
            tipoAccesorio.classList.toggle('d-none', !accesorio);
            tipoAccesorio.querySelectorAll('select').forEach(campo => { campo.disabled = !accesorio; });
        }
    }

    tipoSelect.addEventListener('change', mostrarFicha);
    mostrarFicha();  // también al volver con errores del servidor, con el tipo ya elegido
});

  document.getElementById('formArticulo').addEventListener('submit', function (event) {
    event.preventDefault();  // Detener envío por defecto

    const marcaInput = document.getElementById('id_prod_marca');
    const modeloInput = document.getElementById('id_prod_modelo');
    const feedback = document.getElementById('articuloFeedback'); // div donde mostrarás errores

    const marca = marcaInput.value.trim();
    const modelo = modeloInput.value.trim();

    // Validación básica
    if (!marca || !modelo) {
        feedback.textContent = 'Debe ingresar marca y modelo.';
        feedback.classList.add('text-danger');
        return;
    }

    // Llamada a tu endpoint para verificar existencia
    fetch(`/verificar-articulo-existe/?marca=${encodeURIComponent(marca)}&modelo=${encodeURIComponent(modelo)}`)
        .then(response => response.json())
        .then(data => {
            if (data.existe) {
                feedback.textContent = 'Ya existe un producto con esa marca y modelo.';
                feedback.classList.add('text-danger');
            } else {
                feedback.textContent = '';
                // Si no existe, pedir confirmación y enviar el formulario
                Swal.fire({
                    title: '¿Confirmar?',
                    text: '¿Deseas registrar este producto?',
                    icon: 'question',
                    showCancelButton: true,
                    confirmButtonText: 'Sí, guardar',
                    cancelButtonText: 'Cancelar',
                    reverseButtons: true,
                }).then(function (resultado) {
                    if (resultado.isConfirmed) document.getElementById('formArticulo').submit();
                });
            }
        })
        .catch(error => {
            console.error('Error al verificar artículo:', error);
            feedback.textContent = 'Error al verificar el producto.';
            feedback.classList.add('text-danger');
        });
});