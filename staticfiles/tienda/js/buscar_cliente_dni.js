// Registrar venta: buscar al cliente por DNI (o carnet de extranjería). Al escribir un documento completo que existe,
// se selecciona en la lista de clientes; al elegir un cliente en la lista, su DNI se muestra en el buscador.
document.addEventListener('DOMContentLoaded', function () {
    const buscador = document.getElementById('buscarClienteDni');
    const selector = document.getElementById('cliente');
    const resultado = document.getElementById('resultadoBusquedaCliente');
    if (!buscador || !selector || !resultado) return;

    // Se consulta la lista cada vez, así también incluye al cliente recién registrado desde el modal
    function opciones() { return Array.from(selector.options).filter(function (o) { return o.dataset.dni; }); }
    function nombreDe(opcion) { return opcion.text.replace(opcion.dataset.dni + ' - ', ''); }

    function mostrar(texto, clase) {
        resultado.textContent = texto;
        resultado.className = 'd-block mb-2 ' + clase;
    }

    buscador.addEventListener('input', function () {
        const dni = buscador.value.trim().toUpperCase();
        buscador.value = dni;
        if (!dni) { mostrar('', ''); return; }

        const encontrada = opciones().find(function (o) { return o.dataset.dni.toUpperCase() === dni; });
        if (encontrada) {
            selector.value = encontrada.value;
            mostrar('✔ ' + nombreDe(encontrada), 'text-success');
        } else if (dni.length >= 8) {
            selector.value = '';
            mostrar('No hay un cliente con el documento ' + dni + '. Puedes registrarlo con el botón +.', 'text-danger');
        } else {
            mostrar('Escribe el documento completo (8 dígitos).', 'text-muted');
        }
    });

    // Elegir en la lista rellena el buscador con su DNI
    selector.addEventListener('change', function () {
        const elegida = selector.options[selector.selectedIndex];
        if (elegida && elegida.dataset.dni) {
            buscador.value = elegida.dataset.dni;
            mostrar('✔ ' + nombreDe(elegida), 'text-success');
        } else {
            buscador.value = '';
            mostrar('', '');
        }
    });
});
