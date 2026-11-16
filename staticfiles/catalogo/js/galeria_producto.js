// Detalle de moto / accesorio: al pulsar una miniatura (o deslizar la imagen en el celular) se cambia la foto grande.
document.addEventListener('DOMContentLoaded', function () {
    const principal = document.getElementById('galeriaPrincipal');
    const miniaturas = Array.from(document.querySelectorAll('#galeriaProducto .galeria-mini'));
    if (!principal || miniaturas.length < 2) return;

    let actual = 0;
    function mostrar(indice) {
        actual = (indice + miniaturas.length) % miniaturas.length;
        principal.src = miniaturas[actual].dataset.src;
        miniaturas.forEach(function (m, i) { m.classList.toggle('active', i === actual); });
    }

    miniaturas.forEach(function (miniatura, i) {
        miniatura.addEventListener('click', function () { mostrar(i); });
    });

    // Deslizar con el dedo: a la izquierda la siguiente foto, a la derecha la anterior
    let inicioX = null;
    principal.addEventListener('touchstart', function (e) { inicioX = e.changedTouches[0].clientX; }, { passive: true });
    principal.addEventListener('touchend', function (e) {
        if (inicioX === null) return;
        const diferencia = e.changedTouches[0].clientX - inicioX;
        inicioX = null;
        if (Math.abs(diferencia) > 40) mostrar(actual + (diferencia < 0 ? 1 : -1));
    }, { passive: true });
});
