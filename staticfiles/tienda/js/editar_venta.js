// Editar venta: el método de pago ajusta los montos (efectivo / transferencia) igual que en "Registrar nueva venta".
document.addEventListener('DOMContentLoaded', function () {
  const form = document.getElementById('formEditarVenta');
  const metodo = document.getElementById('metodo_pago');
  const efectivo = document.getElementById('monto_efectivo');
  const transferencia = document.getElementById('monto_transferencia');
  const seccionComprobante = document.getElementById('seccionComprobante');
  const total = parseFloat(form.dataset.total) || 0;

  function nombreMetodo() {
    return metodo.options[metodo.selectedIndex].text.toLowerCase();
  }

  // Con efectivo/transferencia el usuario digita el efectivo y la transferencia es el resto
  function completarTransferencia() {
    const e = parseFloat(efectivo.value) || 0;
    transferencia.value = Math.max(total - e, 0).toFixed(2);
  }

  function aplicarMetodo(cambioDelUsuario) {
    const nombre = nombreMetodo();
    const conTransferencia = nombre === 'transferencia' || nombre === 'efectivo/transferencia';
    seccionComprobante.style.display = conTransferencia ? '' : 'none';
    if (metodo.disabled) return;
    if (nombre === 'efectivo') {
      efectivo.value = total.toFixed(2);
      transferencia.value = '0.00';
      efectivo.readOnly = true;
    } else if (nombre === 'transferencia') {
      efectivo.value = '0.00';
      transferencia.value = total.toFixed(2);
      efectivo.readOnly = true;
    } else {
      efectivo.readOnly = false;
      if (cambioDelUsuario) efectivo.value = '';
      completarTransferencia();
    }
    transferencia.readOnly = true;
  }

  metodo.addEventListener('change', function () { aplicarMetodo(true); });
  efectivo.addEventListener('input', completarTransferencia);
  aplicarMetodo(false);
});
