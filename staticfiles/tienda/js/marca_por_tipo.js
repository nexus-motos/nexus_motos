// Registrar / Editar artículo: el select de Marca ofrece solo las marcas del tipo del producto
// (motos: las del tipo MOTOCICLETA; accesorios: las del Tipo elegido). Las listas se administran en
// Configuración → Variables. El servidor vuelve a validar que la marca sea del tipo.
document.addEventListener('DOMContentLoaded', function () {
    const contenedor = document.getElementById('campo-marca');
    const datos = document.getElementById('marcas-por-tipo');
    const selMarca = document.getElementById('id_prod_marca');
    if (!contenedor || !datos || !selMarca) return;

    const marcasPorTipo = JSON.parse(datos.textContent);
    const selGrupo = document.getElementById('id_prod_grupo');   // solo en el alta
    const selTipo = document.getElementById('id_prod_tipo');     // solo accesorios
    // Marca que ya tenía el producto (Editar): se conserva aunque no esté en la lista
    const original = contenedor.dataset.original || '';

    function tipoActual() {
        const grupo = selGrupo ? selGrupo.value : contenedor.dataset.grupo;
        if (grupo === 'MOTOCICLETA') return 'MOTOCICLETA';
        if (grupo === 'ACCESORIO') return selTipo ? selTipo.value : '';
        return '';
    }

    function actualizar() {
        const elegida = selMarca.value;
        const tipo = tipoActual();
        const marcas = (marcasPorTipo[tipo] || []).slice();
        if (original && !marcas.includes(original)) marcas.push(original);

        selMarca.innerHTML = '';
        const vacia = new Option(tipo ? 'Seleccionar...' : 'Primero elige el tipo', '');
        selMarca.add(vacia);
        marcas.forEach(function (marca) { selMarca.add(new Option(marca, marca)); });
        // Se conserva la marca elegida si sigue siendo válida para el tipo
        selMarca.value = marcas.includes(elegida) ? elegida : '';
        // Sin tipo elegido la marca queda inactiva
        selMarca.disabled = !tipo;
    }

    [selGrupo, selTipo].forEach(function (elemento) {
        if (elemento) elemento.addEventListener('change', actualizar);
    });
    actualizar();
});
