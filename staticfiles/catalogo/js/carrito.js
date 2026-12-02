function mostrarSpinner() {
    document.getElementById('overlay-spinner').style.display = 'flex';
}

function ocultarSpinner() {
    document.getElementById('overlay-spinner').style.display = 'none';
}

function qs(el, sel) { return el.querySelector(sel); }
function qsa(sel, root = document) { return Array.from(root.querySelectorAll(sel)); }

function setCheckoutBlock(bloquear) {
  const btn = document.getElementById('btn-checkout');
  const alertBox = document.getElementById('alerta-checkout');
  if (!btn || !alertBox) return;

  btn.disabled = !!bloquear;
  alertBox.classList.toggle('d-none', !bloquear);
}

function renderResumen(resumen, totalItems) {
  if (resumen) {
    const carCant = document.getElementById('carro-cant');
    const cant = document.getElementById('resumen-cant');
    const sub = document.getElementById('resumen-subtotal');
    const tot = document.getElementById('resumen-total');
    if (carCant) carCant.textContent = resumen.cantidad_total;
    if (cant) cant.textContent = resumen.cantidad_total;
    if (sub) sub.textContent = Number(resumen.total).toFixed(2);
    if (tot) tot.textContent = Number(resumen.total).toFixed(2);
    setCheckoutBlock(resumen.bloqueo_checkout);
  }
  // badge global del carrito (si existe en tu layout)
  const badge = document.getElementById('contador-carrito');
  if (badge && typeof totalItems !== 'undefined') {
    badge.textContent = totalItems;
  }
}

function aplicarEstadoFila(row, estado, stock, cantidad) {
  // datasets
  row.dataset.estado = estado;
  row.dataset.stock = stock;
  row.dataset.cantidad = cantidad;

  // elementos
  const btnMenos = qs(row, '.btn-menos');
  const btnMas = qs(row, '.btn-mas');
  const spanCant = qs(row, '.cantidad');
  const label = qs(row, '.max-label');
  const btnEliminar = qs(row, '.btn-eliminar');

  // cantidad visible
  if (spanCant) spanCant.textContent = cantidad;

  // defaults
  let labelText = '';
  let labelIsAlert = false;
  let minusDisabled = (cantidad <= 1);
  let plusDisabled = false;

  if (stock <= 0) {
    // Casuística 4
    labelText = 'Agotado';
    labelIsAlert = true;
    minusDisabled = true;
    plusDisabled = true;
    if (btnEliminar) btnEliminar.classList.add('btn-eliminar-alerta');
  } else if (cantidad > stock) {
    // Casuística 3
    labelText = `Máx ${stock} unidades`;
    labelIsAlert = true;
    plusDisabled = true;
    if (btnEliminar) btnEliminar.classList.remove('btn-eliminar-alerta');
  } else if (cantidad === stock) {
    // Casuística 2
    labelText = `Máx ${stock} unidades`;
    labelIsAlert = true;
    plusDisabled = true;
    if (btnEliminar) btnEliminar.classList.remove('btn-eliminar-alerta');
  } else {
    // Casuística 1
    labelText = `Máx ${stock} unidades`;
    labelIsAlert = false;
    plusDisabled = false;
    if (btnEliminar) btnEliminar.classList.remove('btn-eliminar-alerta');
  }

  // aplicar en DOM
  if (btnMenos) btnMenos.disabled = minusDisabled;
  if (btnMas) btnMas.disabled = plusDisabled;
  if (label) {
    label.textContent = labelText;
    label.classList.toggle('estado-alerta', labelIsAlert);
    label.classList.toggle('estado-max', !labelIsAlert);
  }
}

function cambiarCantidad(row, delta) {
  const key = row.dataset.key;

  mostrarSpinner();

  fetch('/catalogo/carrito/cambiar-cantidad/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': CSRF_TOKEN
    },
    body: JSON.stringify({ key, delta })
  })
  .then(r => r.json())
  .then(data => {
    if (!data.success) {
      Swal.fire({
          title: 'Error',
          text: data.mensaje || 'No se pudo actualizar la cantidad.',
          icon: 'error',
          allowOutsideClick: false,
          allowEscapeKey: false
      });
      return;
    }

    const it = data.item;
    aplicarEstadoFila(row, it.estado, parseInt(it.stock || 0, 10), parseInt(it.cantidad || 1, 10));

    // Actualizar resumen / badge
    renderResumen(data.resumen, data.total_items);

    // Si por efecto del cambio un producto queda fuera de reglas (no debería),
    // el bloqueo_checkout viene actualizado desde el servidor.
  })
  .catch(error => {
    console.error("Error:", error);
  })
  .finally(() => {
    ocultarSpinner();
  });
}

function eliminarProducto(row) {
  const key = row.dataset.key;

  mostrarSpinner();

  fetch('/catalogo/carrito/eliminar/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': CSRF_TOKEN
    },
    body: JSON.stringify({ key })
  })
  .then(r => r.json())
  .then(data => {
    if (!data.success) {
      Swal.fire({
          title: 'Error',
          text: data.mensaje || 'No se pudo eliminar el producto.',
          icon: 'error',
          allowOutsideClick: false,
          allowEscapeKey: false
      });
      return;
    }

    // Eliminar del DOM
    row.remove();

    // Si no quedan productos, reemplaza la vista
    const cont = document.getElementById('carrito-contenido');
    if (cont && data.total_items === 0) {
      cont.innerHTML = `
        <div class="text-center py-5">
          <h4 class="text-secondary fw-bold">Tu Carrito está vacío</h4>
        </div>`;
    }

    // Actualizar resumen/badge
    renderResumen(data.resumen, data.total_items);
  })
  .catch(error => {
    console.error("Error:", error);
  })
  .finally(() => {
    ocultarSpinner();
  });
}

// Validadores
const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const onlyDigits = /^\d+$/;

function validateFacturaFields(data) {
  // RUC de 11 dígitos con razón social y dirección ya autocompletadas desde Factiliza (el usuario solo escribe el RUC)
  if (!onlyDigits.test(data.ruc || '') || String(data.ruc || '').length !== 11) return false;
  return Boolean(data.razon_social && data.direccion);
}

// RUC -> razón social y dirección (Factiliza). El usuario solo escribe el RUC; los otros dos campos son de solo lectura.
// `alCambiar` se llama cada vez que cambia el estado, para revalidar el formulario.
function enlazarRuc(inputRuc, inputRazon, inputDireccion, estadoEl, alCambiar) {
  let peticion = 0;   // descarta la respuesta de una consulta anterior si el usuario siguió escribiendo

  function mostrar(mensaje, clase) {
    estadoEl.textContent = mensaje || '';
    estadoEl.className = 'form-text estado-ruc ' + (clase || '');
    inputRuc.classList.toggle('is-invalid', clase === 'text-danger');
    inputRuc.classList.toggle('is-valid', clase === 'text-success');
  }
  function vaciar() {
    inputRazon.value = '';
    inputDireccion.value = '';
  }

  inputRuc.addEventListener('input', async () => {
    inputRuc.value = inputRuc.value.replace(/\D/g, '');   // solo números
    const ruc = inputRuc.value;
    const id = ++peticion;
    vaciar();
    if (ruc.length < 11) {
      mostrar('');
      if (alCambiar) alCambiar();
      return;
    }
    mostrar('Consultando RUC…', 'text-muted');
    if (alCambiar) alCambiar();
    try {
      const res = await fetch(`/catalogo/carrito/ruc/consultar/?ruc=${encodeURIComponent(ruc)}`);
      const js = await res.json();
      if (id !== peticion) return;
      if (js.success) {
        inputRazon.value = js.razon_social || '';
        inputDireccion.value = js.direccion || '';
        mostrar('RUC encontrado', 'text-success');
      } else {
        mostrar(js.error || 'No encontramos ese RUC.', 'text-danger');
      }
    } catch (e) {
      if (id === peticion) mostrar('No pudimos consultar el RUC. Inténtalo de nuevo.', 'text-danger');
    } finally {
      if (id === peticion && alCambiar) alCambiar();
    }
  });
}

// Borra el mensaje y las marcas de validación del RUC dentro de un contenedor (al cancelar o desmarcar la factura)
function limpiarEstadoRuc(contenedor) {
  const estado = contenedor.querySelector('.estado-ruc');
  if (estado) { estado.textContent = ''; estado.className = 'form-text estado-ruc'; }
  contenedor.querySelectorAll('[name="ruc"]').forEach(i => i.classList.remove('is-invalid', 'is-valid'));
}

function setReadonly(formEl, readonly) {
  const cls = 'input-readonly';
  formEl.querySelectorAll('input,select').forEach(el => {
    // No aplicar a los campos de la sección factura
    if (el.closest('#factura-nl-fields')) return;

    if (readonly) {
      el.classList.add(cls);
      el.setAttribute('readonly', 'readonly');
      //el.setAttribute('disabled', 'disabled');
    } else {
      el.classList.remove(cls);
      el.removeAttribute('readonly');
      //el.removeAttribute('disabled');
    }
  });
}

// ==== LOGUEADO: checkbox -> modal factura (opcional) ====
const checkFactura = document.getElementById('check-factura');
if (checkFactura) {
  const modalFacturaEl = document.getElementById('modalFactura');
  const modalFactura = new bootstrap.Modal(modalFacturaEl);
  const formFactura = document.getElementById('form-factura');
  const btnCancelFactura = document.getElementById('cancel-factura');
  const btnSaveFactura = document.getElementById('save-factura');

  // El RUC autocompleta razón social y dirección (Factiliza)
  enlazarRuc(formFactura.elements.ruc, formFactura.elements.razon_social, formFactura.elements.direccion,
             formFactura.querySelector('.estado-ruc'));

  checkFactura.addEventListener('change', () => {
    if (checkFactura.checked) {
      // Si marca, abrimos modal
      modalFactura.show();
    } else {
      // Si desmarca y había factura guardada → confirmar
      if (window.FACTURA_GUARDADA) {
        e.preventDefault(); // prevenimos cambio inmediato
        Swal.fire({
          title: '¿Seguro que ya no deseas factura?',
          text: 'Se eliminarán los datos de facturación guardados.',
          icon: 'warning',
          showCancelButton: true,
          confirmButtonText: 'Sí, eliminar',
          cancelButtonText: 'No, mantener',
          allowOutsideClick: false,
          allowEscapeKey: false
        }).then(result => {
          if (result.isConfirmed) {
            checkFactura.checked = false;
            formFactura.reset();
            limpiarEstadoRuc(formFactura);
            window.FACTURA_GUARDADA = false;
            fetch('/catalogo/carrito/factura/clear/', { 
              method: 'POST', 
              headers: { 'X-CSRFToken': CSRF_TOKEN } 
            });
          } else {
            checkFactura.checked = true;
          }
        });
      }
    }
  });

  btnCancelFactura.addEventListener('click', () => {
    checkFactura.checked = false;
    formFactura.reset();
    limpiarEstadoRuc(formFactura);
    fetch('/catalogo/carrito/factura/clear/', { method: 'POST', headers: { 'X-CSRFToken': CSRF_TOKEN } });
    window.FACTURA_GUARDADA = false;
  });

  btnSaveFactura.addEventListener('click', async () => {
    const data = Object.fromEntries(new FormData(formFactura).entries());
    // validar
    if (!validateFacturaFields(data)) {
      Swal.fire({
          title: 'Datos incompletos',
          text: 'Ingresa un RUC válido de 11 dígitos y espera a que se complete la razón social y la dirección.',
          icon: 'warning',
          allowOutsideClick: false,
          allowEscapeKey: false
      });
      return;
    }
    mostrarSpinner();
    try {
      const res = await fetch('/catalogo/carrito/factura/set/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
        body: JSON.stringify({ ruc: data.ruc })   // razón social y dirección las vuelve a consultar el servidor
      });
      const js = await res.json();
      if (!js.success) throw new Error(js.message || 'No se pudo guardar la factura');
      window.FACTURA_GUARDADA = true;
      modalFactura.hide();
    } catch (e) {
      console.error(e);
      Swal.fire({
          title: 'Error',
          text: e.message || 'No se pudo guardar los datos de facturación',
          icon: 'error',
          allowOutsideClick: false,
          allowEscapeKey: false
      });
      checkFactura.checked = false;
    } finally {
      ocultarSpinner();
    }
  });
}

// ==== SIN SESIÓN: ventana "Ingresa a tu cuenta" (Ya tengo cuenta / Soy nuevo) ====
// Para comprar hay que tener sesión: quien ya es cliente inicia sesión y quien es nuevo crea su cuenta aquí mismo.
const modalCuentaEl = document.getElementById('modalCuenta');
const modalCuenta = modalCuentaEl ? new bootstrap.Modal(modalCuentaEl) : null;
const formIngreso = document.getElementById('form-ingreso');
const btnIngresar = document.getElementById('btn-ingresar');
const formCliente = document.getElementById('form-cliente');   // pestaña "Soy nuevo"
const btnSaveCliente = document.getElementById('save-cliente');
const tipoDocEl = document.getElementById('tipo_doc');
const numDocEl = document.getElementById('num_doc');
const estadoDocEl = document.getElementById('estado-doc');
const TEXTO_AYUDA_DOC = '8 dígitos para DNI, 12 para CE.';
const PASSWORD_MIN = 8;

// Estado de las validaciones de "Soy nuevo"
let ultimoDocConsultado = '';     // "TIPO:número" ya consultado, para no repetir la consulta al salir del campo
let datosAutocompletados = false; // hay datos puestos por Factiliza: se borran si cambia el documento
let documentoRegistrado = false;  // el documento ya tiene cuenta: debe iniciar sesión
let correoRepetido = false;       // el correo ya pertenece a otra cuenta
let telefonoRepetido = false;     // el teléfono ya pertenece a otra cuenta

function validateDoc(tipo, nro) {
  if (!onlyDigits.test(nro || '')) return false;
  if (tipo === 'DNI') return String(nro).length === 8;
  if (tipo === 'CE') return String(nro).length === 12;
  return false;
}

function evaluateClienteForm() {
  if (!formCliente) return;
  const fd = Object.fromEntries(new FormData(formCliente).entries());
  // Documento, correo y teléfono deben ser nuevos
  let ok = validateDoc(fd.tipo_documento, fd.documento) && !documentoRegistrado && !correoRepetido && !telefonoRepetido;
  // Datos base
  ok = ok && fd.nombre && fd.paterno && fd.materno && emailRegex.test(fd.correo || '');
  ok = ok && fd.telefono && fd.direccion && fd.nacimiento && fd.sexo;
  // Contraseña elegida por el cliente
  ok = ok && (fd.password || '').length >= PASSWORD_MIN && fd.password === fd.password2;
  if (btnSaveCliente) btnSaveCliente.disabled = !ok;
}

function evaluateIngresoForm() {
  if (!formIngreso) return;
  const fd = Object.fromEntries(new FormData(formIngreso).entries());
  btnIngresar.disabled = !(onlyDigits.test(fd.documento || '') && (fd.password || '').length > 0);
}

// Aviso bajo "Confirmar contraseña"
function actualizarEstadoPassword() {
  const el = document.getElementById('estado-pass');
  if (!el || !formCliente) return;
  const p1 = formCliente.elements.password.value, p2 = formCliente.elements.password2.value;
  let texto = '', clase = '';
  if (p1 && p1.length < PASSWORD_MIN) { texto = `Mínimo ${PASSWORD_MIN} caracteres.`; clase = 'text-danger'; }
  else if (p2 && p1 !== p2) { texto = 'Las contraseñas no coinciden.'; clase = 'text-danger'; }
  el.textContent = texto;
  el.className = 'form-text ' + clase;
}

// Cierra la ventana de cuenta y espera a que termine de cerrarse (con respaldo por si el evento no llega)
function cerrarModalCuenta() {
  return new Promise((resolve) => {
    if (!modalCuenta || !modalCuentaEl.classList.contains('show')) return resolve();
    modalCuentaEl.addEventListener('hidden.bs.modal', () => resolve(), { once: true });
    modalCuenta.hide();
    setTimeout(resolve, 800);
  });
}

// Tras entrar o crear la cuenta: se cierra la ventana, se avisa y se recarga el carrito (ya con la sesión iniciada)
async function avisarYRecargar(titulo, texto) {
  await cerrarModalCuenta();
  return Swal.fire({
    title: titulo, text: texto, icon: 'success', confirmButtonText: 'Continuar',
    allowOutsideClick: false, allowEscapeKey: false
  }).then(() => window.location.reload());
}

// Mostrar / ocultar contraseña
document.querySelectorAll('.toggle-pass').forEach(btn => {
  btn.addEventListener('click', () => {
    const input = document.getElementById(btn.dataset.target);
    const mostrar = input.type === 'password';
    input.type = mostrar ? 'text' : 'password';
    btn.querySelector('i').className = mostrar ? 'bx bx-hide' : 'bx bx-show';
  });
});


if (modalCuentaEl) {
  const formDato = (name) => formCliente.querySelector(`[name="${name}"]`);
  const CAMPOS_FACTILIZA = ['nombre', 'paterno', 'materno', 'direccion'];   // los que puede poner Factiliza
  const CAMPOS_DNI = ['nombre', 'paterno', 'materno'];                       // los que quedan bloqueados

  // Correo y teléfono no pueden pertenecer a otra cuenta
  const duplicados = {
    correo: { el: formDato('correo'), fb: document.getElementById('fb-correo'),
              msg: 'Este correo ya está registrado con otra cuenta.', marcar: (v) => { correoRepetido = v; } },
    telefono: { el: formDato('telefono'), fb: document.getElementById('fb-telefono'),
                msg: 'Este teléfono ya está registrado con otra cuenta.', marcar: (v) => { telefonoRepetido = v; } },
  };

  function limpiarDuplicado(campo) {
    const d = duplicados[campo];
    d.marcar(false);
    d.el.classList.remove('is-invalid');
    d.fb.textContent = '';
  }

  async function validarDuplicado(campo) {
    const d = duplicados[campo];
    const valor = d.el.value.trim();
    if (!valor || (campo === 'correo' && !emailRegex.test(valor))) return;
    try {
      const res = await fetch(`/catalogo/carrito/cliente/validar/?${campo}=${encodeURIComponent(valor)}`);
      const js = await res.json();
      if (d.el.value.trim() !== valor) return;   // cambió mientras consultaba
      if (js[campo]) {
        d.marcar(true);
        d.fb.textContent = d.msg;
        d.el.classList.add('is-invalid');
      }
    } catch (e) {
      console.error(e);
    } finally {
      evaluateClienteForm();
    }
  }

  // Ajusta el largo máximo del documento según el tipo
  function actualizarMaxLength() {
    numDocEl.maxLength = tipoDocEl.value === 'CE' ? 12 : 8;
    numDocEl.value = numDocEl.value.slice(0, numDocEl.maxLength);   // por si pegó más de lo permitido
  }
  actualizarMaxLength();

  function setEstadoDoc(mensaje, clase) {
    estadoDocEl.textContent = mensaje;
    estadoDocEl.className = 'form-text ' + (clase || '');
  }

  // Lleva a la pestaña "Ya tengo cuenta" con el documento ya escrito
  function irAIngreso(doc) {
    bootstrap.Tab.getOrCreateInstance(document.getElementById('tab-ingreso-btn')).show();
    if (formIngreso && doc) {
      formIngreso.elements.documento.value = doc;
      evaluateIngresoForm();
      formIngreso.elements.password.focus();
    }
  }

  function avisarDocumentoRegistrado() {
    estadoDocEl.className = 'form-text text-danger';
    estadoDocEl.innerHTML = 'Este documento ya está registrado. <a href="#" id="ir-ingreso">Inicia sesión aquí</a>.';
    document.getElementById('ir-ingreso').addEventListener('click', (e) => {
      e.preventDefault();
      irAIngreso(numDocEl.value.trim());
    });
  }

  function bloquearNombres(bloquear) {
    CAMPOS_DNI.forEach(name => {
      const el = formDato(name);
      el.classList.toggle('input-readonly', bloquear);
      if (bloquear) el.setAttribute('readonly', 'readonly'); else el.removeAttribute('readonly');
    });
  }

  // Si el documento cambia, se borran los datos que había puesto Factiliza y se desbloquea todo
  function reiniciarDatosDocumento() {
    ultimoDocConsultado = '';
    documentoRegistrado = false;
    numDocEl.classList.remove('is-invalid');
    if (datosAutocompletados) {
      CAMPOS_FACTILIZA.forEach(name => { formDato(name).value = ''; });
      datosAutocompletados = false;
    }
    bloquearNombres(false);
    setEstadoDoc(TEXTO_AYUDA_DOC, '');
    evaluateClienteForm();
  }

  // DNI nuevo: Factiliza completa nombre, apellidos y dirección; nombre y apellidos quedan bloqueados
  async function autocompletarDni(dni) {
    setEstadoDoc('Consultando DNI…', 'text-muted');
    try {
      const res = await fetch(`/catalogo/registro/consultar-dni/?dni=${encodeURIComponent(dni)}`);
      const js = await res.json();
      if (numDocEl.value.trim() !== dni) return;   // el usuario cambió el documento mientras tanto
      if (js.success && js.nombres) {
        formDato('nombre').value = js.nombres || '';
        formDato('paterno').value = js.apellido_paterno || '';
        formDato('materno').value = js.apellido_materno || '';
        if (js.direccion) formDato('direccion').value = js.direccion;
        bloquearNombres(true);
        datosAutocompletados = true;
        setEstadoDoc('Datos encontrados. Completa los demás campos.', 'text-success');
      } else {
        setEstadoDoc(js.error || 'No encontramos ese DNI. Completa tus datos.', 'text-danger');
      }
    } catch (e) {
      console.error(e);
      setEstadoDoc('No pudimos consultar el DNI. Completa tus datos manualmente.', 'text-danger');
    }
  }

  // Verifica el documento: si ya tiene cuenta debe iniciar sesión; si es nuevo y es DNI, Factiliza completa los datos.
  // Se ejecuta al completar el número y al salir del campo (no repite si el documento es el mismo).
  async function buscarDocumento() {
    const tipo = tipoDocEl.value;
    const doc = numDocEl.value.trim();

    numDocEl.classList.remove('is-invalid');
    if (doc && !validateDoc(tipo, doc)) {   // no cumple el largo -> marcar error
      numDocEl.classList.add('is-invalid');
      return;
    }
    if (!validateDoc(tipo, doc)) return;    // vacío -> salir

    const clave = `${tipo}:${doc}`;
    if (clave === ultimoDocConsultado) return;   // ya consultado
    ultimoDocConsultado = clave;
    documentoRegistrado = false;
    setEstadoDoc('Verificando documento…', 'text-muted');

    try {
      const res = await fetch(`/catalogo/carrito/cliente/validar/?tipo=${encodeURIComponent(tipo)}&documento=${encodeURIComponent(doc)}`);
      const js = await res.json();
      if (numDocEl.value.trim() !== doc) return;   // cambió mientras consultaba
      if (js.documento) {
        documentoRegistrado = true;
        numDocEl.classList.add('is-invalid');
        avisarDocumentoRegistrado();
      } else if (tipo === 'DNI') {
        await autocompletarDni(doc);               // CE: se llena a mano
      } else {
        setEstadoDoc(TEXTO_AYUDA_DOC, '');
      }
    } catch (e) {
      console.error(e);
      ultimoDocConsultado = '';
      setEstadoDoc('No pudimos verificar el documento. Inténtalo de nuevo.', 'text-danger');
    } finally {
      evaluateClienteForm();
    }
  }

  formCliente.addEventListener('input', () => { actualizarEstadoPassword(); evaluateClienteForm(); });

  // Cuando cambie el tipo de documento
  tipoDocEl.addEventListener('change', () => {
    actualizarMaxLength();
    reiniciarDatosDocumento();
  });

  // Solo números; al completar el documento se verifica solo (sin esperar a salir del campo)
  numDocEl.addEventListener('input', () => {
    numDocEl.value = numDocEl.value.replace(/\D/g, '');
    numDocEl.classList.remove('is-invalid');
    if (validateDoc(tipoDocEl.value, numDocEl.value.trim())) {
      buscarDocumento();
    } else if (ultimoDocConsultado) {
      reiniciarDatosDocumento();   // editó un documento ya consultado: ya no corresponden los datos
    }
  });
  numDocEl.addEventListener('blur', buscarDocumento);

  // Teléfono: solo números, y no puede estar en otra cuenta
  duplicados.telefono.el.addEventListener('input', () => {
    duplicados.telefono.el.value = duplicados.telefono.el.value.replace(/\D/g, '');
    limpiarDuplicado('telefono');
  });
  duplicados.telefono.el.addEventListener('blur', () => validarDuplicado('telefono'));

  // Correo: no puede estar en otra cuenta
  duplicados.correo.el.addEventListener('input', () => limpiarDuplicado('correo'));
  duplicados.correo.el.addEventListener('blur', () => validarDuplicado('correo'));

  // Al cerrar la ventana se limpian los dos formularios
  modalCuentaEl.addEventListener('hidden.bs.modal', () => {
    formCliente.reset();
    setReadonly(formCliente, false);
    formIngreso.reset();
    ultimoDocConsultado = '';
    datosAutocompletados = false;
    documentoRegistrado = false;
    limpiarDuplicado('correo');
    limpiarDuplicado('telefono');
    numDocEl.classList.remove('is-invalid');
    setEstadoDoc(TEXTO_AYUDA_DOC, '');
    document.getElementById('error-ingreso').textContent = '';
    document.getElementById('error-registro').textContent = '';
    actualizarEstadoPassword();
    evaluateClienteForm();
    evaluateIngresoForm();
  });

  // ---- Ya tengo cuenta: iniciar sesión ----
  formIngreso.addEventListener('input', evaluateIngresoForm);
  formIngreso.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      if (!btnIngresar.disabled) btnIngresar.click();
    }
  });
  btnIngresar.addEventListener('click', async () => {
    const fd = Object.fromEntries(new FormData(formIngreso).entries());
    const error = document.getElementById('error-ingreso');
    error.textContent = '';
    btnIngresar.disabled = true;
    try {
      const res = await fetch('/catalogo/carrito/cuenta/ingresar/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
        body: JSON.stringify({ documento: fd.documento, password: fd.password })
      });
      const js = await res.json().catch(() => ({}));
      if (!js.success) throw new Error(js.message || 'No se pudo iniciar sesión. Inténtalo de nuevo.');
      // Cuenta con contraseña temporal (altas anteriores): debe cambiarla antes de comprar
      if (js.cambiar_pwd) { window.location.href = js.url_cambiar; return; }
      await avisarYRecargar('Sesión iniciada', 'Ya puedes continuar con tu compra.');
    } catch (e) {
      error.textContent = e.message;
      evaluateIngresoForm();
    }
  });

  // ---- Soy nuevo: crear la cuenta (queda con la sesión iniciada) ----
  btnSaveCliente.addEventListener('click', async () => {
    const fd = Object.fromEntries(new FormData(formCliente).entries());
    const error = document.getElementById('error-registro');
    error.textContent = '';
    btnSaveCliente.disabled = true;
    mostrarSpinner();
    try {
      const res = await fetch('/catalogo/carrito/cuenta/registrar/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
        body: JSON.stringify(fd)
      });
      const js = await res.json().catch(() => ({}));
      if (!js.success) throw new Error(js.message || 'No se pudo crear la cuenta. Inténtalo de nuevo.');
      ocultarSpinner();
      await avisarYRecargar('Cuenta creada', 'Ya iniciaste sesión. Revisa tu carrito y continúa con tu compra.');
    } catch (e) {
      ocultarSpinner();
      error.textContent = e.message;
      evaluateClienteForm();
    }
  });
}

async function iniciarCheckoutMP() {
  try {
    mostrarSpinner();

    const res = await fetch('/catalogo/carrito/crear_preferencia/', {
      method: 'POST',
      headers: { 'X-CSRFToken': CSRF_TOKEN }
    });
    const data = await res.json();

    // La sesión caducó (o nunca se inició): el servidor exige cuenta para pagar
    if (res.status === 401 && modalCuenta) {
      window.IS_AUTH = false;
      modalCuenta.show();
      return;
    }

    const mp = new MercadoPago(window.MP_PUBLIC_KEY, { locale: 'es-PE' });
    mp.checkout({
      preference: { id: data.id },
      autoOpen: true
    });
  } catch (e) {
    console.error('Error creando preferencia:', e);
    Swal.fire({
        title: 'Error',
        text: 'No se pudo iniciar el pago.',
        icon: 'error',
        allowOutsideClick: false,
        allowEscapeKey: false
    });
  } finally {
    ocultarSpinner();
  }
}

// Listeners
document.addEventListener('DOMContentLoaded', () => {
  const filas = qsa('.producto-carrito');

  // Inicializar estado visual de cada fila desde datasets renderizados por Django
  filas.forEach(row => {
    const stock = parseInt(row.dataset.stock || 0, 10);
    const cantidad = parseInt(row.dataset.cantidad || 1, 10);
    const estado = row.dataset.estado || 'ok';
    aplicarEstadoFila(row, estado, stock, cantidad);

    const btnMas = qs(row, '.btn-mas');
    const btnMenos = qs(row, '.btn-menos');
    const btnEliminar = qs(row, '.btn-eliminar');

    if (btnMas) {
      btnMas.addEventListener('click', () => cambiarCantidad(row, +1));
    }
    if (btnMenos) {
      btnMenos.addEventListener('click', () => cambiarCantidad(row, -1));
    }
    if (btnEliminar) {
      btnEliminar.addEventListener('click', () => eliminarProducto(row));
    }
  });

  // Botón checkout: si está bloqueado, mostramos el aviso (ya visible);
  // si el usuario hace click estando bloqueado, solo resaltamos el aviso.
  const btnCheckout = document.getElementById('btn-checkout');
  const alerta = document.getElementById('alerta-checkout');

  if (btnCheckout) {
    btnCheckout.addEventListener('click', async (e) => {
      // 1. Si está deshabilitado → mostrar aviso
      if (btnCheckout.disabled) {
        e.preventDefault();
        if (alerta) {
          alerta.classList.remove('d-none');
          alerta.classList.add('shake');
          setTimeout(() => alerta.classList.remove('shake'), 600);
        }
        return;
      }

      // 2. Si no autenticado → abrir la ventana para iniciar sesión o crear la cuenta
      if (!window.IS_AUTH && modalCuenta) {
        e.preventDefault();
        modalCuenta.show();
        return;
      }

      // 3. Si autenticado y quiere factura → abrir modal factura primero
      if (window.IS_AUTH && checkFactura && checkFactura.checked) {
        const mustConfirm = !window.FACTURA_GUARDADA;
        if (mustConfirm) {
          e.preventDefault();
          const mf = bootstrap.Modal.getOrCreateInstance(document.getElementById('modalFactura'));
          mf.show();
          return;
        }
      }

      // 4. Si todo OK → iniciar checkout con MP
      await iniciarCheckoutMP();
    });
  }

});
