# from django.forms import ModelForm
from django import forms
from django.db.models import Q
from .models import TblUsuario, TblTipoUsuario,TblCargo, TblProducto, TblProveedor,TblCliente, TblEntrada, TblOpcion
from .variantes import ErrorVariantes, validar_seleccion, sincronizar_variantes, colores_disponibles, tallas_disponibles, seleccion_actual  # variantes: color / talla (Fase 1)
from django.contrib.auth.hashers import make_password
from datetime import date, timedelta
from django.utils import timezone
from decimal import Decimal, ROUND_DOWN
import re

class LoginForm(forms.Form):
    usuario  = forms.CharField(max_length=45, required=True)
    password = forms.CharField(widget=forms.PasswordInput, required=True)

# Opciones para tipo de documento

SEXO = [
    ('', 'Seleccionar...'),
    ('FEMENINO', 'Femenino'),
    ('MASCULINO', 'Masculino'),
]

TIPO_DOCUMENTO_OPCIONES = [
    ('', 'Seleccionar...'),
    ('DNI', 'DNI'),
    ('CE', 'Carnet de extranjería'),
]

MOTOR_CILINDRADA = [
    ('', 'Seleccionar...'),
    ('110', '110'),
    ('150', '150'),
    ('200', '200'),
    ('250', '250'),
    ('300', '300'),
]

# Categorías de una moto (lista configurable CATEGORIA): se pueden marcar hasta MAX_CATEGORIAS y se guardan en
# tbl_producto.prod_categoria (VARCHAR(100)) separadas por ", " (p. ej. "DEPORTIVA, PISTERA").
MAX_CATEGORIAS = 3
LARGO_CATEGORIA = 100
# Valor escrito mal en datos anteriores
CATEGORIAS_CORREGIDAS = {'ELECTRIA': 'ELÉCTRICA'}


def canonico(valor, opciones):
    """El valor tal como figura en la lista, si coincide sin distinguir mayúsculas ('Nexus' -> 'NEXUS'); si no, el valor tal cual
    (dato anterior que no está en la lista)."""
    valor = (valor or '').strip()
    return next((o for o in opciones if o.casefold() == valor.casefold()), valor)


def categorias_de_texto(texto, opciones=()):
    """'Deportiva, Pistera' -> ['DEPORTIVA', 'PISTERA'] según la lista (corrige 'Electria' de datos anteriores)."""
    partes = [c.strip() for c in (texto or '').split(',') if c.strip()]
    return [canonico(CATEGORIAS_CORREGIDAS.get(c.upper(), c), opciones) for c in partes]

class RegistroUsuarioForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=False,  # No obligatorio para no forzar cambio al editar
        label='Contraseña'
    )
    class Meta:
        model = TblUsuario
        fields = [
            'usuario_tipodocumento',
            'usuario_nrodocumento',
            'usuario_nombre',
            'usuario_paterno',
            'usuario_materno',
            'usuario_direccion',           
            'usuario_fechanac',
            'usuario_sexo',
            'usuario_email',
            'cargo',
            'username',
            'password'
        ]

        labels = {
            'usuario_tipodocumento': 'Tipo de documento',
            'usuario_nrodocumento': 'Número de documento',
            'usuario_nombre': 'Nombre',
            'usuario_paterno': 'Apellido paterno',
            'usuario_materno': 'Apellido materno',
            'usuario_direccion': 'Dirección',
            'usuario_fechanac': 'Fecha de nacimiento',
            'usuario_sexo': 'Sexo',
            'usuario_email': 'Correo electrónico',
            'cargo': 'Cargo',
            'username': 'Nombre de usuario',
            'password': 'Contraseña'
        }

        widgets = {
            'usuario_tipodocumento': forms.Select(choices=TIPO_DOCUMENTO_OPCIONES, attrs={'class': 'form-control'}),
            'usuario_nrodocumento': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_paterno': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_materno': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_fechanac': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'usuario_sexo': forms.Select(choices=SEXO, attrs={'class': 'form-control'}),
            'usuario_email': forms.TextInput(attrs={'class': 'form-control'}),
            'cargo': forms.Select(attrs={'class': 'form-control'}),
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'password': forms.PasswordInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Excluir "Sin_cargo" de cargo
        self.fields['cargo'].queryset = TblCargo.objects.exclude(cargo_emp_descrip__iexact="Sin_cargo")
        self.fields['cargo'].empty_label = "Seleccionar..."

        # Rango de año para fecha de nacimiento
        hoy = timezone.localdate()
        edad_min = hoy.replace(year=hoy.year - 70)
        edad_max = hoy.replace(year=hoy.year - 18)
        self.fields['usuario_fechanac'].widget.attrs['min'] = edad_min.isoformat()
        self.fields['usuario_fechanac'].widget.attrs['max'] = edad_max.isoformat()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.password = make_password(self.cleaned_data["password"])
        # Desde aquí solo se crea personal: el tipo es siempre "Empleado" (el cargo define sus permisos).
        # Los clientes se registran en la tienda online.
        user.tipo_usuario = TblTipoUsuario.objects.get(tipo_usuario_descrip__iexact='Empleado')
        if commit:
            user.save()
        return user

class EditarUsuarioForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '********'
        }),
        required=False,
        label='Contraseña'
    )

    class Meta:
        model = TblUsuario
        fields = ['usuario_direccion', 'usuario_email', 'tipo_usuario', 'cargo', 'password']
        labels = {
            'usuario_direccion': 'Dirección',
            'usuario_email': 'Correo electrónico',
            'tipo_usuario': 'Tipo de usuario',
            'cargo': 'Cargo',
            'password': 'Contraseña'
        }
        widgets = {
            'usuario_direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'usuario_email': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo_usuario': forms.Select(attrs={'class': 'form-control'}),
            'cargo': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        # Usuario que está editando: nadie cambia su propio cargo (no se quita el acceso ni deja al sistema sin administrador)
        self.editor = kwargs.pop('editor', None)
        super().__init__(*args, **kwargs)
        # Excluir "Cliente" de tipo_usuario
        self.fields['tipo_usuario'].queryset = TblTipoUsuario.objects.exclude(tipo_usuario_descrip__iexact="Cliente")
        # Cambiar la etiqueta por defecto
        self.fields['tipo_usuario'].empty_label = "Seleccionar..."
        # Cargo: el que define los permisos (tienda/permisos.py); "Sin_cargo" es solo de los clientes
        self.fields['cargo'].queryset = TblCargo.objects.exclude(cargo_emp_descrip__iexact="Sin_cargo")
        self.fields['cargo'].empty_label = "Seleccionar..."
        self.es_propio = bool(self.editor and self.instance.pk and self.editor.pk == self.instance.pk)
        if self.es_propio:
            # Deshabilitado: Django ignora lo que llegue en el POST y conserva el valor actual
            self.fields['cargo'].disabled = True
        if self.instance.pk:
            # Marcador visual que NO será guardado
            self.initial['password'] = '********'

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if password == '********':
            # No quiere cambiar la contraseña
            return None
        return password

    def clean_usuario_email(self):
        email = self.cleaned_data.get('usuario_email')
        if TblUsuario.objects.exclude(pk=self.instance.pk).filter(usuario_email=email).exists():
            raise forms.ValidationError("Este correo electrónico ya está en uso por otro usuario.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")

        if password:  # Cambió la contraseña
            user.password = make_password(password)
        else:  # No cambió: conservar contraseña actual
            if self.instance.pk:
                user.password = TblUsuario.objects.get(pk=self.instance.pk).password

        if commit:
            user.save()
        return user

# Ficha técnica por tipo de producto (mismos grupos que en Detalle artículo)
CAMPOS_FICHA_MOTO = [
    'prod_motor', 'prod_cilindrada', 'prod_potencia', 'prod_aniofabricacion',
    'prod_freno_delantero', 'prod_freno_posterior', 'prod_neumatico_delantero', 'prod_neumatico_posterior',
    'prod_suspension_delantera', 'prod_suspension_posterior', 'prod_rendimiento_galon', 'prod_categoria',
]
CAMPOS_FICHA_ACCESORIO = ['prod_tipo', 'prod_certificacion', 'prod_material']
CAMPOS_FICHA_TEXTO = [c for c in CAMPOS_FICHA_MOTO + CAMPOS_FICHA_ACCESORIO if c not in ('prod_motor', 'prod_categoria', 'prod_tipo')]

# Grupo del producto (antes "tipo"): decide la ficha técnica y el prefijo del código interno
GRUPOS_PRODUCTO = [('', 'Seleccionar...'), ('MOTOCICLETA', 'MOTOCICLETA'), ('ACCESORIO', 'ACCESORIO')]
# Tipo que llevan las motos (igual que las ya registradas); el de los accesorios se elige de la lista TIPO (CASCO, GUANTE...)
TIPO_MOTOCICLETA = TblOpcion.TIPO_MOTOCICLETA


class ArticuloForm(forms.ModelForm):
    imagen_archivo = forms.FileField(
        required=False,  # El requerido lo manejamos manualmente en clean()
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-control',
            'accept': 'image/*'
        })
    )

    # Categorías de la moto: casillas, hasta MAX_CATEGORIAS. Las choices (lista CATEGORIA + las antiguas del producto) se cargan en __init__.
    prod_categoria = forms.MultipleChoiceField(
        required=False, label=f'Categoría (máx. {MAX_CATEGORIAS})',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input', 'data-max': str(MAX_CATEGORIAS)}),
        error_messages={'invalid_choice': 'La categoría "%(value)s" no es válida.'},
    )

    # Tipo (solo accesorios) y Marca: se eligen de las listas configurables. Las choices se cargan en __init__; el JS
    # (marca_por_tipo.js) deja en Marca solo las del tipo elegido y el servidor lo vuelve a validar en clean().
    prod_tipo = forms.ChoiceField(label='Tipo', widget=forms.Select(attrs={'class': 'form-control'}),
                                  error_messages={'invalid_choice': 'El tipo "%(value)s" no está en la lista de tipos activos.'})
    prod_marca = forms.ChoiceField(label='Marca', widget=forms.Select(attrs={'class': 'form-control'}),
                                   error_messages={'invalid_choice': 'La marca "%(value)s" no está en la lista de marcas activas.'})

    # Solo se elige al registrar; no se cambia al editar (ver ArticuloEditarForm)
    prod_grupo = forms.ChoiceField(
        choices=GRUPOS_PRODUCTO,
        label='Grupo',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    # Variantes: qué características usa el producto y qué colores / tallas tiene.
    # Motos y accesorios: siempre color (prod_usa_color se fuerza en clean; no se muestra). Accesorios: la talla es opcional.
    prod_usa_color = forms.BooleanField(required=False, label='Usa color', widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))
    prod_usa_talla = forms.BooleanField(required=False, label='Talla', widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))
    var_colores = forms.MultipleChoiceField(required=False, label='Colores', widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
                                            error_messages={'invalid_choice': 'El color "%(value)s" no está en la lista de colores activos.'})
    var_tallas = forms.MultipleChoiceField(required=False, label='Tallas', widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
                                           error_messages={'invalid_choice': 'La talla "%(value)s" no está en la lista de tallas activas.'})

    class Meta:
        model = TblProducto
        fields = ['prod_grupo', 'prod_marca', 'prod_modelo', 'prod_descripcion',
                  'prod_usa_color', 'prod_usa_talla'] + CAMPOS_FICHA_MOTO + CAMPOS_FICHA_ACCESORIO
        labels = {
            'prod_marca': 'Marca',
            'prod_modelo': 'Modelo',
            'prod_motor': 'Motor',
            'prod_cilindrada': 'Cilindrada',
            'prod_potencia': 'Potencia',
            'prod_aniofabricacion': 'Año de fabricación',
            'prod_freno_delantero': 'Freno delantero',
            'prod_freno_posterior': 'Freno posterior',
            'prod_neumatico_delantero': 'Neumático delantero',
            'prod_neumatico_posterior': 'Neumático posterior',
            'prod_suspension_delantera': 'Suspensión delantera',
            'prod_suspension_posterior': 'Suspensión posterior',
            'prod_rendimiento_galon': 'Rendimiento por galón',
            'prod_tipo': 'Tipo',
            'prod_certificacion': 'Certificación (opcional)',
            'prod_material': 'Material',
            'prod_descripcion': 'Descripción',
        }
        widgets = {
            'prod_modelo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Modelo'}),
            'prod_motor': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Breve descripción del motor'}),
            'prod_descripcion': forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Descripción del producto', 'rows': 3}),
            **{campo: forms.TextInput(attrs={'class': 'form-control'}) for campo in CAMPOS_FICHA_TEXTO},
        }

    def __init__(self, *args, **kwargs):
        # Aquí se determina si el producto ya tiene imagen, para luego decidir si la imagen es obligatoria
        self.tiene_imagen = kwargs.pop('tiene_imagen', False)
        # Imagen de un intento anterior rechazado ({'token', 'nombre', 'ruta'}): el navegador vacía el campo de archivo al
        # volver a mostrar el formulario, así que la vista la conserva y el formulario la reenvía con un campo oculto
        pendiente = kwargs.pop('imagen_pendiente', None) or {}
        self.imagen_pendiente_token = pendiente.get('token', '')
        self.imagen_pendiente_nombre = pendiente.get('nombre', '')
        super().__init__(*args, **kwargs)

        # Solo se registran/editan los campos de ficha que corresponden al grupo del producto.
        # Producto existente: el grupo guardado (sin grupo -> ambos).
        # Registro nuevo: el grupo elegido al enviar; antes de elegir se muestran ambos y el JS oculta el que no aplica.
        # Los campos quitados no se tocan al guardar.
        if self.instance and self.instance.pk:
            self.grupo = self.instance.prod_grupo
        elif self.is_bound:
            self.grupo = self.data.get('prod_grupo')
        else:
            self.grupo = None
        if self.grupo == 'MOTOCICLETA':
            self.campos_ficha = CAMPOS_FICHA_MOTO
        elif self.grupo == 'ACCESORIO':
            self.campos_ficha = CAMPOS_FICHA_ACCESORIO
        elif self.is_bound and not (self.instance and self.instance.pk):
            self.campos_ficha = []  # tipo no elegido o inválido: solo se reporta ese error
        else:
            self.campos_ficha = CAMPOS_FICHA_MOTO + CAMPOS_FICHA_ACCESORIO
        for campo in CAMPOS_FICHA_MOTO + CAMPOS_FICHA_ACCESORIO:
            if campo not in self.campos_ficha:
                del self.fields[campo]

        # Grupo cuya ficha se muestra al abrir. Registro nuevo sin enviar: MOTOCICLETA ya elegida, así la ficha
        # se ve de inmediato (como en Editar); los campos del otro grupo se renderizan deshabilitados hasta que se elija.
        self.grupo_inicial = self.grupo
        if not (self.instance and self.instance.pk) and not self.is_bound and 'prod_grupo' in self.fields:
            self.grupo_inicial = 'MOTOCICLETA'
            self.fields['prod_grupo'].initial = 'MOTOCICLETA'
            for campo in CAMPOS_FICHA_ACCESORIO:
                self.fields[campo].widget.attrs['disabled'] = 'disabled'

        producto_existente = self.instance if (self.instance and self.instance.pk) else None

        # Categorías marcadas al editar. Si el producto tiene alguna que ya no está en la lista (p. ej. "Naked"),
        # se ofrece también para no perderla al guardar.
        if 'prod_categoria' in self.fields:
            lista = TblOpcion.nombres(TblOpcion.CATEGORIA)
            actuales = categorias_de_texto(producto_existente.prod_categoria, lista) if producto_existente else []
            antiguas = [c for c in actuales if c not in lista]
            self.fields['prod_categoria'].choices = [(c, c) for c in lista + antiguas]
            self.initial['prod_categoria'] = actuales

        # Tipo (accesorios) y Marca desde las listas. El valor guardado se conserva aunque ya no esté en la lista
        # (dato anterior) y se ajusta a como figura en ella si solo cambian las mayúsculas ('Nexus' -> 'NEXUS').
        self.marcas_por_tipo = TblOpcion.marcas_por_tipo()
        if 'prod_tipo' in self.fields:
            tipos = [t for t in TblOpcion.nombres(TblOpcion.TIPO) if t != TIPO_MOTOCICLETA]
            actual = canonico(producto_existente.prod_tipo, tipos) if producto_existente else ''
            self.fields['prod_tipo'].choices = [('', 'Seleccionar...')] + [(t, t) for t in tipos + ([actual] if actual and actual not in tipos else [])]
            if actual:
                self.initial['prod_tipo'] = actual
        todas_marcas = list(dict.fromkeys(m for marcas in self.marcas_por_tipo.values() for m in marcas))
        self.marca_actual = canonico(producto_existente.prod_marca, todas_marcas) if producto_existente else ''
        extra = [self.marca_actual] if self.marca_actual and self.marca_actual not in todas_marcas else []
        self.fields['prod_marca'].choices = [('', 'Seleccionar...')] + [(m, m) for m in todas_marcas + extra]
        if self.marca_actual:
            self.initial['prod_marca'] = self.marca_actual

        # Colores y tallas elegibles (listas activas + los que el producto ya usa) y selección actual al editar
        self.fields['var_colores'].choices = [(n, n) for n in colores_disponibles(producto_existente)]
        self.fields['var_tallas'].choices = [(n, n) for n in tallas_disponibles(producto_existente)]
        if producto_existente is not None and not self.is_bound:
            colores, tallas = seleccion_actual(producto_existente)
            self.initial['var_colores'] = colores
            self.initial['var_tallas'] = tallas

    def clean_prod_categoria(self):
        marcadas = self.cleaned_data.get('prod_categoria') or []
        if len(marcadas) > MAX_CATEGORIAS:
            raise forms.ValidationError(f'Elige como máximo {MAX_CATEGORIAS} categorías.')
        # En el orden de la lista (no en el de los clics) y como un solo texto separado por comas
        orden = [valor for valor, _ in self.fields['prod_categoria'].choices]
        texto = ', '.join(c for c in orden if c in marcadas)
        if len(texto) > LARGO_CATEGORIA:
            raise forms.ValidationError(f'Las categorías elegidas superan los {LARGO_CATEGORIA} caracteres: elige menos.')
        return texto or None

    def clean(self):
        cleaned_data = super().clean()
        imagen = self.files.get('imagen_archivo')

        # Si no tiene imagen previa y no se sube una nueva (ni hay una conservada de un intento anterior), lanzar error
        if not self.tiene_imagen and not imagen and not self.imagen_pendiente_token:
            self.add_error('imagen_archivo', 'Debes subir una imagen.')

        # Producto nuevo: las motos llevan el tipo MOTOCICLETA (no se pide en el formulario)
        if not (self.instance and self.instance.pk) and self.grupo == 'MOTOCICLETA':
            self.instance.prod_tipo = TIPO_MOTOCICLETA

        # La marca debe ser del tipo del producto (motos: tipo MOTOCICLETA). Se acepta la marca que ya tenía el producto.
        marca = cleaned_data.get('prod_marca')
        if marca and self.grupo in ('MOTOCICLETA', 'ACCESORIO'):
            tipo = TIPO_MOTOCICLETA if self.grupo == 'MOTOCICLETA' else cleaned_data.get('prod_tipo')
            if tipo and marca != self.marca_actual and marca not in self.marcas_por_tipo.get(tipo, []):
                self.add_error('prod_marca', f'La marca "{marca}" no pertenece al tipo {tipo}.')

        # Accesorio: el material es obligatorio (la certificación es opcional)
        if self.grupo == 'ACCESORIO' and 'prod_material' in self.fields and not (cleaned_data.get('prod_material') or '').strip():
            self.add_error('prod_material', 'Ingresa el material.')

        # Variantes: se validan según el grupo (moto y accesorio: siempre color; accesorio: la talla es opcional).
        # Si un valor ya se rechazó como no válido, no se agrega además el aviso de "falta marcar".
        if self.grupo and 'var_colores' not in self.errors and 'var_tallas' not in self.errors:
            try:
                usa_color, usa_talla = validar_seleccion(
                    self.grupo, cleaned_data.get('prod_usa_color'), cleaned_data.get('prod_usa_talla'),
                    cleaned_data.get('var_colores') or [], cleaned_data.get('var_tallas') or [],
                    self.instance if (self.instance and self.instance.pk) else None,
                )
                cleaned_data['prod_usa_color'], cleaned_data['prod_usa_talla'] = usa_color, usa_talla
            except ErrorVariantes as error:
                self.add_error(error.campo, str(error))

        return cleaned_data

    def recordar_imagen(self, token, nombre):
        """La vista guardó la imagen subida en este intento: se muestra el aviso y se reenvía el token en el siguiente."""
        self.imagen_pendiente_token = token
        self.imagen_pendiente_nombre = nombre

    def guardar_variantes(self, producto):
        """Crea / reactiva / desactiva las variantes según lo elegido. Llamar con el producto ya guardado (dentro de la misma transacción)."""
        sincronizar_variantes(producto, self.cleaned_data.get('var_colores') or [], self.cleaned_data.get('var_tallas') or [])

    def _marcado(self, nombre):
        valor = self[nombre].value()
        return valor not in (None, False, '', 'False', 'false', '0')

    @property
    def var_visibilidad(self):
        """Qué partes de la sección Variantes se ven al abrir (el JS las actualiza al cambiar el grupo o las casillas)."""
        moto = self.grupo_inicial == 'MOTOCICLETA'
        accesorio = self.grupo_inicial == 'ACCESORIO'
        return {
            'usa': accesorio,
            'colores': moto or accesorio,
            'tallas': accesorio and self._marcado('prod_usa_talla'),
        }

    max_categorias = MAX_CATEGORIAS  # lo usa _categoria_campo.html (data-max del grupo de casillas)

    @property
    def ficha_bound(self):
        # Campos de ficha técnica del tipo del producto, en el orden de Detalle artículo
        return [self[campo] for campo in self.campos_ficha]

    @property
    def ficha_moto_bound(self):
        return [self[campo] for campo in CAMPOS_FICHA_MOTO if campo in self.fields]

    @property
    def ficha_accesorio_bound(self):
        return [self[campo] for campo in CAMPOS_FICHA_ACCESORIO if campo in self.fields]

    @property
    def marcas_json(self):
        """Para marca_por_tipo.js: {tipo: [marcas activas]}; las motos usan las del tipo MOTOCICLETA."""
        return self.marcas_por_tipo


class ArticuloEditarForm(ArticuloForm):
    # El grupo del producto no se cambia al editar
    prod_grupo = None

    class Meta(ArticuloForm.Meta):
        fields = [campo for campo in ArticuloForm.Meta.fields if campo != 'prod_grupo']


# Tipo de suministro del proveedor: se guarda como texto en tbl_proveedor.proveedor_suministro,
# p. ej. "MOTOCICLETAS, FLETE, repuestos importados": los tipos marcados en orden fijo y, al final,
# el texto de OTROS tal cual (sin la palabra "OTROS").
SUMINISTRO_OPCIONES = [
    ('MOTOCICLETAS', 'MOTOCICLETAS'),
    ('ACCESORIOS', 'ACCESORIOS'),
    ('FLETE', 'FLETE'),
    ('MECANICA', 'MECANICA'),
    ('OTROS', 'OTROS'),
]
_SUMINISTRO_CONOCIDOS = {valor for valor, _ in SUMINISTRO_OPCIONES if valor != 'OTROS'}
_SUMINISTRO_TOKEN_RE = re.compile(r'\s*([^,]+?)\s*(?:,\s*|$)')
_SUMINISTRO_PREFIJO_OTROS_RE = re.compile(r'^OTROS\s*:\s*', re.IGNORECASE)  # formato anterior: "OTROS: texto"


def parsear_suministro(valor):
    """Texto guardado -> (lista de tipos marcados, texto de OTROS).

    Se marcan los tipos conocidos que aparecen al inicio; todo lo que sigue desde el primer
    texto no reconocido es el texto de OTROS. Así no se pierde el texto libre anterior a los
    checkboxes ni el formato anterior "OTROS: texto".
    """
    resto = (valor or '').strip()
    tipos = []
    while resto:
        m = _SUMINISTRO_TOKEN_RE.match(resto)
        if not m or m.group(1).upper() not in _SUMINISTRO_CONOCIDOS:
            break
        tipos.append(m.group(1).upper())
        resto = resto[m.end():]
    otros = _SUMINISTRO_PREFIJO_OTROS_RE.sub('', resto.strip()).strip()
    marcados = [v for v, _ in SUMINISTRO_OPCIONES if v in tipos and v != 'OTROS']
    if otros:
        marcados.append('OTROS')
    return marcados, otros


class ProveedorForm(forms.ModelForm):
    suministro_tipos = forms.MultipleChoiceField(
        choices=SUMINISTRO_OPCIONES,
        required=False,
        label='Tipo de suministro',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input campo-manual'}),
    )
    suministro_otros = forms.CharField(
        required=False,
        label='Otro tipo de suministro',
        widget=forms.TextInput(attrs={'class': 'form-control campo-manual', 'placeholder': 'Especifique el tipo de suministro', 'autocomplete': 'off'}),
    )

    class Meta:
        model = TblProveedor
        fields = ['proveedor_ruc', 'proveedor_nombre', 'proveedor_dpto', 'proveedor_prov', 'proveedor_dsto',
                  'proveedor_direccion', 'proveedor_telefono', 'proveedor_email', 'proveedor_contacto',
                  'proveedor_cta_bco', 'proveedor_suministro', 'proveedor_descripcion']
        labels = {
            'proveedor_ruc': 'RUC',
            'proveedor_nombre': 'Razón social',
            'proveedor_dpto': 'Departamento',
            'proveedor_prov': 'Provincia',
            'proveedor_dsto': 'Distrito',
            'proveedor_direccion': 'Dirección',
            'proveedor_telefono': 'Teléfono',
            'proveedor_email': 'Correo electrónico',
            'proveedor_contacto': 'Nombre de contacto',
            'proveedor_cta_bco': 'Número de cuenta bancaria',
            'proveedor_suministro': 'Tipo de suministro',
            'proveedor_descripcion': 'Descripción',
        }
        widgets = {
            'proveedor_ruc': forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'numeric', 'maxlength': '11', 'autocomplete': 'off', 'placeholder': 'Ingrese los 11 dígitos del RUC'}),
            'proveedor_nombre': forms.TextInput(attrs={'class': 'form-control campo-auto', 'readonly': 'readonly'}),
            'proveedor_dpto': forms.TextInput(attrs={'class': 'form-control campo-auto', 'readonly': 'readonly'}),
            'proveedor_prov': forms.TextInput(attrs={'class': 'form-control campo-auto', 'readonly': 'readonly'}),
            'proveedor_dsto': forms.TextInput(attrs={'class': 'form-control campo-auto', 'readonly': 'readonly'}),
            'proveedor_direccion': forms.TextInput(attrs={'class': 'form-control campo-auto', 'readonly': 'readonly'}),
            'proveedor_telefono': forms.TextInput(attrs={'class': 'form-control campo-manual', 'inputmode': 'numeric'}),
            'proveedor_email': forms.TextInput(attrs={'class': 'form-control campo-manual'}),
            'proveedor_contacto': forms.TextInput(attrs={'class': 'form-control campo-manual'}),
            'proveedor_cta_bco': forms.Textarea(attrs={'class': 'form-control campo-manual', 'rows': 3}),
            # No se muestra: se arma en clean() a partir de los checkboxes (suministro_tipos / suministro_otros)
            'proveedor_suministro': forms.HiddenInput(),
            'proveedor_descripcion': forms.Textarea(attrs={'class': 'form-control campo-manual', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # La migración de columnas es opcional para filas antiguas
        for nombre in ('proveedor_dpto', 'proveedor_prov', 'proveedor_dsto', 'proveedor_contacto',
                       'proveedor_cta_bco', 'proveedor_suministro', 'proveedor_descripcion'):
            self.fields[nombre].required = False

        # Al editar: marcar los checkboxes según lo guardado
        if self.instance and self.instance.pk:
            tipos, otros = parsear_suministro(self.instance.proveedor_suministro)
            self.initial['suministro_tipos'] = tipos
            self.initial['suministro_otros'] = otros

    def clean(self):
        cleaned_data = super().clean()
        tipos = cleaned_data.get('suministro_tipos') or []
        otros = (cleaned_data.get('suministro_otros') or '').strip()

        partes = [valor for valor, _ in SUMINISTRO_OPCIONES if valor in tipos and valor != 'OTROS']
        if 'OTROS' in tipos:
            if otros:
                partes.append(otros)
            else:
                self.add_error('suministro_otros', 'Indique cuál es el otro tipo de suministro.')
        suministro = ', '.join(partes)
        if len(suministro) > 255:
            self.add_error('suministro_otros', 'El tipo de suministro es demasiado largo (máximo 255 caracteres en total).')
            suministro = ''  # evita además el error genérico de longitud del campo oculto

        cleaned_data['proveedor_suministro'] = suministro or None
        return cleaned_data

class ClienteForm(forms.ModelForm):
    class Meta:
        model = TblCliente
        fields = ['cliente_tipodocumento', 'cliente_nrodocumento', 'cliente_nombre', 'cliente_paterno', 'cliente_materno', 'cliente_direccion', 'cliente_fechanac', 'cliente_telefono', 'cliente_email', 'cliente_sexo']

        labels = {
            'cliente_nrodocumento': 'Número de documento',
            'cliente_tipodocumento': 'Tipo de documento',
            'cliente_nombre': 'Nombres',
            'cliente_paterno': 'Apellido paterno',
            'cliente_materno': 'Apellido materno',
            'cliente_fechanac': 'Fecha de nacimiento',
            'cliente_telefono': 'Teléfono',
            'cliente_email': 'Email',
            'cliente_sexo': 'Sexo',
            'cliente_direccion':  'Dirección',
        }
        widgets = {
            'cliente_nrodocumento': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_tipodocumento': forms.Select(choices=TIPO_DOCUMENTO_OPCIONES, attrs={'class': 'form-control'}),
            'cliente_nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_paterno': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_materno': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_fechanac': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'cliente_telefono': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_email': forms.TextInput(attrs={'class': 'form-control'}),
            'cliente_sexo': forms.Select(choices=SEXO, attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # El documento de un cliente con cuenta es su usuario de acceso (y está ligado a sus compras): no se edita.
        # Un campo deshabilitado ignora lo que llegue por POST y conserva el valor guardado.
        if self.instance and self.instance.pk and self.instance.usuario_id:
            for campo in ('cliente_tipodocumento', 'cliente_nrodocumento'):
                self.fields[campo].disabled = True
            self.fields['cliente_nrodocumento'].help_text = 'El documento es el usuario de acceso del cliente y no se puede cambiar.'

    def _repetido_en_otra_cuenta(self, campo_cliente, campos_usuario, valor):
        """True si el valor ya lo tiene otro cliente u otra cuenta de usuario (se excluye la propia)."""
        otros = TblCliente.objects.filter(**{f'{campo_cliente}__iexact': valor}).exclude(pk=self.instance.pk)
        if otros.exists():
            return True
        if not campos_usuario:
            return False
        filtro = Q()
        for c in campos_usuario:
            filtro |= Q(**{f'{c}__iexact': valor})
        return TblUsuario.objects.filter(filtro).exclude(pk=self.instance.usuario_id).exists()

    def clean_cliente_email(self):
        """Al editar, un correo nuevo no puede ser de otra cuenta (un correo repetido rompe `recuperar_cuenta`). Solo se revisa si
        cambió, para no bloquear por duplicados antiguos al editar otros datos."""
        correo = (self.cleaned_data.get('cliente_email') or '').strip()
        if self.instance.pk and correo and 'cliente_email' in self.changed_data \
                and self._repetido_en_otra_cuenta('cliente_email', ('usuario_email', 'email'), correo):
            raise forms.ValidationError('Este correo ya está registrado con otra cuenta.')
        return correo

    def clean_cliente_telefono(self):
        """Al editar, un teléfono nuevo no puede ser de otro cliente (solo si cambió, por los duplicados antiguos)."""
        telefono = (self.cleaned_data.get('cliente_telefono') or '').strip()
        if self.instance.pk and telefono and 'cliente_telefono' in self.changed_data \
                and self._repetido_en_otra_cuenta('cliente_telefono', (), telefono):
            raise forms.ValidationError('Este teléfono ya está registrado con otra cuenta.')
        return telefono

