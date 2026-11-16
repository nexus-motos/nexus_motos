// Categoría de la moto: casillas con un máximo de opciones marcadas (data-max del grupo #id_prod_categoria).
// Al marcar una más del máximo se desmarca y se avisa; el servidor valida lo mismo.
document.addEventListener('DOMContentLoaded', function () {
    const grupo = document.getElementById('id_prod_categoria');
    if (!grupo) return;
    const maximo = parseInt(grupo.dataset.max, 10) || 3;

    const aviso = document.createElement('small');
    aviso.className = 'text-danger d-none';
    aviso.textContent = 'Puedes elegir como máximo ' + maximo + ' categorías.';
    grupo.insertAdjacentElement('afterend', aviso);

    grupo.addEventListener('change', function (e) {
        if (!e.target.matches('input[type="checkbox"]')) return;
        const marcadas = grupo.querySelectorAll('input[type="checkbox"]:checked').length;
        if (marcadas > maximo) {
            e.target.checked = false;
            aviso.classList.remove('d-none');
        } else {
            aviso.classList.add('d-none');
        }
    });
});
