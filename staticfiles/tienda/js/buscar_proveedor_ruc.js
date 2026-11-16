// Registrar compra: buscar al proveedor por RUC. Al escribir un RUC completo que existe, se selecciona en la lista
// de proveedores; al elegir un proveedor en la lista, su RUC se muestra en el buscador.
document.addEventListener('DOMContentLoaded', function () {
    const buscador = document.getElementById('buscarProveedorRuc');
    const selector = document.getElementById('proveedor');
    const resultado = document.getElementById('resultadoBusquedaProveedor');
    if (!buscador || !selector || !resultado) return;

    // Se consulta la lista cada vez, así también incluye al proveedor recién registrado desde el modal
    function opciones() { return Array.from(selector.options).filter(function (o) { return o.dataset.ruc; }); }

    function mostrar(texto, clase) {
        resultado.textContent = texto;
        resultado.className = 'd-block mb-2 ' + clase;
    }

    buscador.addEventListener('input', function () {
        const ruc = buscador.value.replace(/\D/g, '');
        buscador.value = ruc;
        if (!ruc) { mostrar('', ''); return; }

        const encontrada = opciones().find(function (o) { return o.dataset.ruc === ruc; });
        if (encontrada) {
            selector.value = encontrada.value;
            selector.dispatchEvent(new Event('change'));   // revisa el N° de documento con el proveedor elegido
            mostrar('✔ ' + encontrada.text, 'text-success');
        } else if (ruc.length >= 11) {
            selector.value = '';
            mostrar('No hay un proveedor activo con el RUC ' + ruc + '. Puedes registrarlo con el botón +.', 'text-danger');
        } else {
            mostrar('Escribe el RUC completo (11 dígitos).', 'text-muted');
        }
    });

    // Elegir en la lista rellena el buscador con su RUC
    selector.addEventListener('change', function () {
        const elegida = selector.options[selector.selectedIndex];
        if (elegida && elegida.dataset.ruc) {
            buscador.value = elegida.dataset.ruc;
            mostrar('✔ ' + elegida.text, 'text-success');
        } else {
            buscador.value = '';
            mostrar('', '');
        }
    });
});
