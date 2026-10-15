function inicializarRegistroProveedor() {
    const btnGuardar = document.getElementById('btnSubmit');
    const estadoRuc = document.getElementById('estado_ruc');
    const ayudaRuc = document.getElementById('ayuda_ruc');

    // Campos que se completan solos con la consulta del RUC (solo lectura)
    const camposAuto = {
        razon_social: document.getElementById('id_proveedor_nombre'),
        departamento: document.getElementById('id_proveedor_dpto'),
        provincia: document.getElementById('id_proveedor_prov'),
        distrito: document.getElementById('id_proveedor_dsto'),
        direccion: document.getElementById('id_proveedor_direccion'),
    };
    // Campos que el usuario escribe a mano: bloqueados hasta tener un RUC válido
    const camposManuales = Array.from(document.querySelectorAll('.campo-manual'));

    function bloquearFormulario() {
        camposManuales.forEach(c => { c.disabled = true; });
        if (btnGuardar) btnGuardar.disabled = true;
    }

    function desbloquearFormulario() {
        camposManuales.forEach(c => { c.disabled = false; });
        if (btnGuardar) btnGuardar.disabled = false;
    }

    function limpiarAutocompletados() {
        Object.values(camposAuto).forEach(c => { c.value = ''; });
    }

    function mostrarEstado(html) {
        estadoRuc.innerHTML = html;
    }

    function escapar(texto) {
        const div = document.createElement('div');
        div.textContent = texto || '';
        return div.innerHTML;
    }

    // Estado inicial: si el formulario vuelve con datos (error de servidor) se deja habilitado
    if (camposAuto.razon_social.value.trim() !== '') {
        desbloquearFormulario();
    } else {
        bloquearFormulario();
    }

    //**** Validar RUC
    const rucInput_ = document.querySelector('#id_proveedor_ruc');
    const feedbackDivRuc = document.createElement('div');

    rucInput_.parentNode.appendChild(feedbackDivRuc);

    function marcarRucInvalido(mensaje) {
        feedbackDivRuc.textContent = mensaje;
        feedbackDivRuc.classList.add('text-danger', 'small');
        rucInput_.classList.add('is-invalid');
    }

    function limpiarFeedbackRuc() {
        feedbackDivRuc.textContent = "";
        feedbackDivRuc.classList.remove('text-danger', 'small');
        rucInput_.classList.remove('is-invalid');
    }

    // Número de la última consulta: descarta respuestas de RUC que ya no es el escrito
    let consultaRuc = 0;

    function consultarRuc(ruc) {
        const consulta = ++consultaRuc;
        rucInput_.readOnly = true;
        mostrarEstado('<span class="text-primary small"><span class="spinner-border spinner-border-sm me-1"></span>Consultando datos del RUC...</span>');

        fetch(`/verificar-proveedor/?ruc=${encodeURIComponent(ruc)}`)
            .then(response => response.json())
            .then(data => {
                if (consulta !== consultaRuc) return null;
                if (data.existeRuc) {
                    mostrarEstado('');
                    marcarRucInvalido(`El RUC "${ruc}" ya ha sido registrado.`);
                    return null;
                }
                return fetch(`/registrar/api/consultar-ruc/?ruc=${encodeURIComponent(ruc)}`)
                    .then(response => response.json())
                    .then(info => {
                        if (consulta !== consultaRuc) return;
                        if (!info.success) {
                            mostrarEstado('');
                            marcarRucInvalido(info.error || 'No se pudo consultar el RUC.');
                            return;
                        }
                        camposAuto.razon_social.value = info.razon_social || '';
                        camposAuto.departamento.value = info.departamento || '';
                        camposAuto.provincia.value = info.provincia || '';
                        camposAuto.distrito.value = info.distrito || '';
                        camposAuto.direccion.value = info.direccion || '';
                        const claseEstado = info.estado === 'ACTIVO' ? 'bg-label-success' : 'bg-label-warning';
                        const claseCondicion = info.condicion === 'HABIDO' ? 'bg-label-success' : 'bg-label-warning';
                        mostrarEstado(
                            `<span class="badge ${claseEstado} me-1">${escapar(info.estado)}</span>` +
                            `<span class="badge ${claseCondicion}">${escapar(info.condicion)}</span>`
                        );
                        ayudaRuc.textContent = 'Datos obtenidos de SUNAT. Complete los demás campos.';
                        desbloquearFormulario();
                        const tel = document.getElementById('id_proveedor_telefono');
                        if (tel) tel.focus();
                    });
            })
            .catch(error => {
                if (consulta !== consultaRuc) return;
                console.error("Error al consultar el ruc:", error);
                mostrarEstado('');
                marcarRucInvalido("Ocurrió un error al consultar el RUC. Intente nuevamente.");
            })
            .finally(() => {
                if (consulta === consultaRuc) {
                    rucInput_.readOnly = false;
                    if (rucInput_.classList.contains('is-invalid')) rucInput_.focus();
                }
            });
    }

    // Solo números y máximo 11 dígitos; al completarlos se consulta automáticamente
    rucInput_.addEventListener('input', function () {
        this.value = this.value.replace(/\D/g, '').slice(0, 11);
        const ruc = this.value;

        // Cualquier cambio invalida la consulta anterior y vuelve a bloquear el formulario
        consultaRuc++;
        limpiarFeedbackRuc();
        mostrarEstado('');
        limpiarAutocompletados();
        bloquearFormulario();
        ayudaRuc.textContent = 'Ingrese el RUC de 11 dígitos: los datos de la empresa se completarán automáticamente.';

        if (ruc.length === 11) {
            if (!/^(10|15|16|17|20)\d{9}$/.test(ruc)) {
                marcarRucInvalido('El RUC debe comenzar con 10, 15, 16, 17 o 20.');
                return;
            }
            consultarRuc(ruc);
        }
    });

    rucInput_.addEventListener('blur', function () {
        const ruc = rucInput_.value.trim();
        if (ruc !== "" && ruc.length < 11) {
            marcarRucInvalido("Ingrese un RUC correcto (11 dígitos).");
        }
    });

    //**** Validar email
    const emailInput_ = document.querySelector('#id_proveedor_email');
    const feedbackDivEmail = document.createElement('div');
    
    emailInput_.parentNode.appendChild(feedbackDivEmail);

    emailInput_.addEventListener('blur', function () {
        const email = emailInput_.value.trim();

        if (email === "") {
            feedbackDivEmail.textContent = "";
            feedbackDivEmail.classList.remove('text-danger', 'small');
            emailInput_.classList.remove('is-invalid');
            return;
        }


        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!emailRegex.test(email)) {
            emailInput_.value = "";
            feedbackDivEmail.textContent = "Ingrese un email correcto.";
            feedbackDivEmail.classList.add('text-danger', 'small');
            emailInput_.classList.add('is-invalid');
            return;
        }

        document.getElementById('loadingOverlay').style.display = 'flex';

        fetch(`/verificar-proveedor/?email=${email}`)
            .then(response => response.json())
            .then(data => {
                if (data.existeEmail) {
                    emailInput_.value = "";
                    feedbackDivEmail.textContent = `El email "${email}" ya ha sido registrado.`;
                    emailInput_.classList.add('is-invalid');
                    feedbackDivEmail.classList.add('text-danger');
                } else {
                    feedbackDivEmail.textContent = "";
                    emailInput_.classList.remove('is-invalid');
                    feedbackDivEmail.classList.remove('text-danger');
                }
            })
            .catch(error => {
                emailInput_.value = "";
                console.error("Error al verificar email:", error);
                feedbackDivEmail.textContent = "Ocurrió un error al verificar el email.";
                emailInput_.classList.add('is-invalid');
            })
            .finally(() => {
                document.getElementById('loadingOverlay').style.display = 'none';
            });
    });

    //**** Validar telefono
    const telfInput = document.querySelector('#id_proveedor_telefono');
    const feedbackDivTelf = document.createElement('div');

    telfInput.parentNode.appendChild(feedbackDivTelf);

    // Solo permitir números y máximo 9 dígitos mientras se escribe
    telfInput.addEventListener('input', function () {
        this.value = this.value.replace(/\D/g, '').slice(0,9);
    });

    telfInput.addEventListener('blur', function () {
        const telefono = telfInput.value.trim();

         // Si está vacío, limpiar feedback y salir sin mostrar error
        if (telefono === "") {
            feedbackDivTelf.textContent = "";
            feedbackDivTelf.classList.remove('text-danger', 'small');
            telfInput.classList.remove('is-invalid');
            return;
        }

        const telfRegex = /^\d{9}$/;

        if (!telfRegex.test(telefono)) {
            telfInput.value = "";
            feedbackDivTelf.textContent = "Ingrese un teléfono correcto (9 dígitos).";
            feedbackDivTelf.classList.add('text-danger', 'small');
            telfInput.classList.add('is-invalid');
            return;
        }

        document.getElementById('loadingOverlay').style.display = 'flex';

        fetch(`/verificar-proveedor/?telefono=${telefono}`)
            .then(response => response.json())
            .then(data => {
                if (data.existeTelefono) {
                    telfInput.value = "";
                    feedbackDivTelf.textContent = `El teléfono "${telefono}" ya ha sido registrado.`;
                    telfInput.classList.add('is-invalid');
                    feedbackDivTelf.classList.add('text-danger');
                } else {
                    feedbackDivTelf.textContent = "";
                    telfInput.classList.remove('is-invalid');
                    feedbackDivTelf.classList.remove('text-danger');
                }
            })
            .catch(error => {
                console.error("Error al verificar teléfono:", error);
                feedbackDivTelf.textContent = "Ocurrió un error al verificar el teléfono.";
                telfInput.classList.add('is-invalid');
            })
            .finally(() => {
                document.getElementById('loadingOverlay').style.display = 'none';
            });
    });
};