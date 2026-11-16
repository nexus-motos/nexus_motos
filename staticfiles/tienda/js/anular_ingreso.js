// Anular una compra (lista y detalle). Pide el motivo, avisa qué se revierte y deja que el servidor decida:
// si la compra ya no es el último movimiento de sus productos, el servidor responde con los motivos del bloqueo.
(function () {
  function esc(t) {
    const d = document.createElement('div');
    d.textContent = t;
    return d.innerHTML;
  }

  const popup = { popup: 'mi-popup-sw', container: 'mi-container-sw' };

  document.addEventListener('click', function (e) {
    const btn = e.target.closest('.btn-anular-ingreso');
    if (!btn) return;
    e.preventDefault();

    const csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;

    Swal.fire({
      title: 'Anular ' + (btn.dataset.entidad || 'compra') + ' N° ' + btn.dataset.numero,
      // Cada pantalla puede traer su propio aviso en data-aviso (HTML propio); si no, el de las compras
      html: btn.dataset.aviso
          || ('<p class="text-start mb-2">Se revertirá el kardex y el stock de cada producto, y se eliminarán los N° de chasis / motor de las motos de esta compra. '
          + 'La compra queda registrada como <strong>anulada</strong>.</p>'
          + '<p class="text-start mb-0">Solo se puede anular si no hay compras ni ventas posteriores de esos productos.</p>'),
      input: 'textarea',
      inputLabel: 'Motivo de la anulación',
      inputPlaceholder: 'Ej.: precio digitado mal',
      inputAttributes: { maxlength: 200 },
      icon: 'warning',
      showCancelButton: true,
      confirmButtonText: 'Anular ' + (btn.dataset.entidad || 'compra'),
      confirmButtonColor: '#d92d20',
      cancelButtonText: 'Cancelar',
      reverseButtons: true,
      showLoaderOnConfirm: true,
      allowOutsideClick: () => !Swal.isLoading(),
      customClass: popup,
      inputValidator: function (valor) {
        if (!valor || valor.trim().length < 5) return 'Escribe el motivo (mínimo 5 caracteres).';
      },
      preConfirm: function (motivo) {
        return fetch(btn.dataset.url, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/x-www-form-urlencoded' },
          body: new URLSearchParams({ motivo: motivo.trim() }),
        })
          .then(r => r.json())
          .catch(() => ({ ok: false, mensaje: 'No se pudo conectar con el servidor.' }));
      },
    }).then(function (res) {
      if (!res.isConfirmed) return;
      const d = res.value;
      if (d.ok) {
        window.location.reload();
        return;
      }
      Swal.fire({
        icon: 'error',
        title: d.mensaje,
        html: d.bloqueos ? '<ul class="text-start mb-0">' + d.bloqueos.map(b => '<li>' + esc(b) + '</li>').join('') + '</ul>' : '',
        confirmButtonText: 'Entendido',
        customClass: popup,
      });
    });
  });
})();
