const overlay = document.getElementById('loadingOverlay');

//**** Documento: valida que no exista y, si es DNI, rellena nombre y apellidos con el API
const tipoDocInput = document.getElementById('tipo_documento');
const docInput = document.getElementById('documento');
const estadoDoc = document.getElementById('estadoDoc');
const ayudaDoc = document.getElementById('ayudaDoc');
const AYUDA_INICIAL = ayudaDoc.textContent;
const camposDni = ['nombre', 'paterno', 'materno', 'direccion'].map(id => document.getElementById(id));
// Si la persona corrige un campo rellenado, deja de ser "automático" y no se borra al cambiar el DNI
camposDni.forEach(c => c.addEventListener('input', () => c.classList.remove('autocompletado')));
let ultimoDocConsultado = '';

function setEstadoDoc(tipo, mensaje) {
    // tipo: 'cargando' | 'ok' | 'error' | ''
    const iconos = {
        cargando: '<span class="spinner-border spinner-border-sm text-primary" role="status"></span>',
        ok: '<i class="bi bi-check-circle-fill"></i>',
        error: '<i class="bi bi-x-circle-fill"></i>',
        '': ''
    };
    estadoDoc.innerHTML = iconos[tipo];
    ayudaDoc.textContent = mensaje || AYUDA_INICIAL;
    ayudaDoc.classList.toggle('text-danger', tipo === 'error');
    docInput.classList.toggle('is-invalid', tipo === 'error');
}

function limpiarAutocompletado() {
    camposDni.forEach(c => {
        if (c.classList.contains('autocompletado')) c.value = '';
        c.classList.remove('autocompletado');
    });
}

async function procesarDocumento() {
    const tipo = tipoDocInput.value;
    const doc = docInput.value.trim();

    if (doc === ultimoDocConsultado) return;
    ultimoDocConsultado = doc;
    limpiarAutocompletado();

    if (tipo === 'DNI' && doc.length > 0 && doc.length < 8) {
        return setEstadoDoc('error', 'El DNI debe tener 8 dígitos.');
    }
    if (doc.length <= 5 || (tipo === 'DNI' && doc.length !== 8)) return setEstadoDoc('');

    setEstadoDoc('cargando', 'Verificando documento...');
    try {
        const existe = await (await fetch(`${URL_VALIDAR_DOC}?documento=${encodeURIComponent(doc)}`)).json();
        if (existe.existe) {
            setEstadoDoc('');
            await Swal.fire({
                icon: 'warning',
                title: 'Cliente ya existe',
                text: 'Ud ya es nuestro cliente. Su usuario es su DNI.',
                confirmButtonText: 'OK',
                allowOutsideClick: false,
                allowEscapeKey: false
            });
            window.location.href = LOGIN_URL;
            return;
        }

        if (tipo !== 'DNI') return setEstadoDoc('ok', 'Documento disponible.');

        // Consulta al API: rellena nombre y apellidos
        const r = await (await fetch(`${URL_CONSULTAR_DNI}?dni=${doc}`)).json();
        if (doc !== docInput.value.trim()) return; // el usuario ya cambió el número
        if (r.success) {
            const valores = [r.nombres, r.apellido_paterno, r.apellido_materno, r.direccion];
            camposDni.forEach((c, i) => {
                c.value = valores[i] || '';
                c.classList.toggle('autocompletado', !!valores[i]);
            });
            setEstadoDoc('ok', 'Datos completados automáticamente. Revisa que sean correctos.');
        } else {
            setEstadoDoc('error', r.error || 'DNI no encontrado.');
        }
    } catch (error) {
        console.error('Error al procesar el documento:', error);
        setEstadoDoc('error', 'No pudimos consultar el documento. Completa tus datos manualmente.');
    }
}

docInput.addEventListener('input', function () {
    this.value = this.value.replace(/\D/g, '');         // solo dígitos
    if (tipoDocInput.value === 'DNI' && this.value.length === 8) procesarDocumento();
    else if (ultimoDocConsultado) { ultimoDocConsultado = ''; limpiarAutocompletado(); setEstadoDoc(''); }
});
docInput.addEventListener('blur', procesarDocumento);

tipoDocInput.addEventListener('change', function () {
    docInput.maxLength = this.value === 'DNI' ? 8 : 12;
    docInput.value = docInput.value.slice(0, docInput.maxLength);
    ultimoDocConsultado = '';
    limpiarAutocompletado();
    setEstadoDoc('');
    if (docInput.value) procesarDocumento();
});

//**** Fecha de nacimiento: no futura y como máximo 110 años atrás
const nacInput = document.getElementById('nacimiento');
(function () {
    const fmt = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const hoy = new Date();
    nacInput.max = fmt(hoy);
    nacInput.min = fmt(new Date(hoy.getFullYear() - 110, hoy.getMonth(), hoy.getDate()));
})();

function validarNacimiento() {
    const v = nacInput.value;
    let msg = '';
    if (!v) msg = 'Ingresa tu fecha de nacimiento.';
    else if (v > nacInput.max) msg = 'La fecha de nacimiento no puede ser futura.';
    else if (v < nacInput.min) msg = 'Ingresa una fecha de nacimiento válida.';
    nacInput.setCustomValidity(msg);   // bloquea el envío y muestra el aviso nativo
    nacInput.classList.toggle('is-invalid', !!msg && !!v);
    return !msg;
}
nacInput.addEventListener('input', validarNacimiento);
nacInput.addEventListener('change', validarNacimiento);
nacInput.addEventListener('blur', function () { if (!validarNacimiento() && this.value) this.reportValidity(); });

document.getElementById('telefono').addEventListener('input', function () {
    this.value = this.value.replace(/\D/g, '');
});

//**** Validar email
const emailInput = document.querySelector('#correo');
const comDivEmail = document.createElement('div');

emailInput.parentNode.appendChild(comDivEmail);

emailInput.addEventListener('blur', function () {
    const email = emailInput.value.trim();

    if (email === "") {
        comDivEmail.textContent = "";
        comDivEmail.classList.remove('text-danger', 'small');
        emailInput.classList.remove('is-invalid');
        return;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email)) {
        emailInput.value = "";
        comDivEmail.textContent = "Ingrese un email correcto.";
        comDivEmail.classList.add('text-danger', 'small');
        emailInput.classList.add('is-invalid');
        return;
    }
    overlay.style.display = 'flex';


    fetch(`/catalogo/registro/validar-email/?email=${email}`)
        .then(response => response.json())
        .then(data => {
            if (data.existeEmail) {
                emailInput.value = "";
                comDivEmail.textContent = `El email "${email}" ya ha sido registrado en otra cuenta.`;
                emailInput.classList.add('is-invalid');
                comDivEmail.classList.add('text-danger');
            } else {
                comDivEmail.textContent = "";
                emailInput.classList.remove('is-invalid');
                comDivEmail.classList.remove('text-danger');
            }
        })
        .catch(error => {
            emailInput.value = "";
            console.error("Error al verificar email:", error);
            comDivEmail.textContent = "Ocurrió un error al verificar el email.";
            emailInput.classList.add('is-invalid');
        })
        .finally(() => {
            overlay.style.display = 'none';
        });
});

document.getElementById('registroForm').addEventListener('submit', function(e) {
    e.preventDefault();
    if (!validarNacimiento()) { nacInput.reportValidity(); return; }

    const form = e.target;
    const formData = new FormData(form);

    // Mostrar swal de procesamiento
    Swal.fire({
        title: "Procesando...",
        text: "Por favor espere",
        allowOutsideClick: false,
        allowEscapeKey: false,
        didOpen: () => {
            Swal.showLoading();
        }
    });

    fetch(form.action, {
        method: 'POST',
        body: formData,
        headers: {'X-CSRFToken': CSRF_TOKEN}
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            Swal.fire('Error', data.error, 'error');
        } else {
            Swal.fire({
                icon: 'success',
                title: 'Registro exitoso',
                text: data.mensaje,
                confirmButtonText: 'OK',
                allowOutsideClick: false,  // <- evita cierre al hacer clic fuera
                allowEscapeKey: false      // <- evita cierre con ESC
            }).then(() => {
                window.location.href = LOGIN_URL;
            });
        }
    })
    .catch(error => {
        Swal.fire('Error', 'Ocurrió un error inesperado.', 'error');
    });
});