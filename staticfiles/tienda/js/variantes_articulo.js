// Sección "Variantes" del formulario de artículo (alta y edición).
// Motos: solo colores. Accesorios: colores siempre y, si se marca "Talla (opcional)", también tallas.
document.addEventListener('DOMContentLoaded', function () {
    const raiz = document.getElementById('variantes-config');
    if (!raiz) return;

    const selGrupo = document.getElementById('id_prod_grupo');   // solo existe en el alta
    const usaTalla = document.getElementById('id_prod_usa_talla');
    const bloques = {
        usa: document.getElementById('var-usa'),
        colores: document.getElementById('var-colores'),
        tallas: document.getElementById('var-tallas'),
    };

    // En el alta el grupo se elige en el selector; al editar es fijo (viene en data-grupo)
    function grupoActual() {
        return selGrupo ? selGrupo.value : raiz.dataset.grupo;
    }

    function mostrar(bloque, visible) {
        bloque.classList.toggle('d-none', !visible);
        // Lo oculto se deshabilita: no se envía ni se valida
        bloque.querySelectorAll('input').forEach(function (campo) { campo.disabled = !visible; });
    }

    function actualizar() {
        const grupo = grupoActual();
        const moto = grupo === 'MOTOCICLETA';
        const accesorio = grupo === 'ACCESORIO';
        mostrar(bloques.usa, accesorio);
        mostrar(bloques.colores, moto || accesorio);
        mostrar(bloques.tallas, accesorio && usaTalla.checked);
    }

    [selGrupo, usaTalla].forEach(function (elemento) {
        if (elemento) elemento.addEventListener('change', actualizar);
    });
    actualizar();
});
