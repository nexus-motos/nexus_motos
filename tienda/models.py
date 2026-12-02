import re
import unicodedata

from django.db import models, transaction
from django.contrib.auth.models import AbstractUser
from django.urls import reverse
from django.utils import timezone


class AuthGroup(models.Model):
    name = models.CharField(unique=True, max_length=150)

    class Meta:
        managed = False
        db_table = 'auth_group'


class AuthGroupPermissions(models.Model):
    id = models.BigAutoField(primary_key=True)
    group = models.ForeignKey(AuthGroup, models.DO_NOTHING)
    permission = models.ForeignKey('AuthPermission', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_group_permissions'
        unique_together = (('group', 'permission'),)


class AuthPermission(models.Model):
    name = models.CharField(max_length=255)
    content_type = models.ForeignKey('DjangoContentType', models.DO_NOTHING)
    codename = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = 'auth_permission'
        unique_together = (('content_type', 'codename'),)


class AuthUser(models.Model):
    password = models.CharField(max_length=128)
    last_login = models.DateTimeField(blank=True, null=True)
    is_superuser = models.IntegerField()
    username = models.CharField(unique=True, max_length=150)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.CharField(max_length=254)
    is_staff = models.IntegerField()
    is_active = models.IntegerField()
    date_joined = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'auth_user'


class AuthUserGroups(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    group = models.ForeignKey(AuthGroup, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_user_groups'
        unique_together = (('user', 'group'),)


class AuthUserUserPermissions(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    permission = models.ForeignKey(AuthPermission, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_user_user_permissions'
        unique_together = (('user', 'permission'),)


class DjangoAdminLog(models.Model):
    action_time = models.DateTimeField()
    object_id = models.TextField(blank=True, null=True)
    object_repr = models.CharField(max_length=200)
    action_flag = models.PositiveSmallIntegerField()
    change_message = models.TextField()
    content_type = models.ForeignKey('DjangoContentType', models.DO_NOTHING, blank=True, null=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'django_admin_log'


class DjangoContentType(models.Model):
    app_label = models.CharField(max_length=100)
    model = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = 'django_content_type'
        unique_together = (('app_label', 'model'),)


class DjangoMigrations(models.Model):
    id = models.BigAutoField(primary_key=True)
    app = models.CharField(max_length=255)
    name = models.CharField(max_length=255)
    applied = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'django_migrations'


class DjangoSession(models.Model):
    session_key = models.CharField(primary_key=True, max_length=40)
    session_data = models.TextField()
    expire_date = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'django_session'


class TblCargo(models.Model):
    cargo_id = models.AutoField(primary_key=True)
    cargo_emp_descrip = models.CharField(max_length=45)

    class Meta:
        managed = False
        db_table = 'tbl_cargo'

    def __str__(self):
        return self.cargo_emp_descrip

class TblCliente(models.Model):
    cliente_id = models.AutoField(primary_key=True)
    cliente_nrodocumento = models.CharField(max_length=45)
    cliente_tipodocumento = models.CharField(max_length=45)
    cliente_nombre = models.CharField(max_length=45)
    cliente_paterno = models.CharField(max_length=45)
    cliente_materno = models.CharField(max_length=45)
    cliente_fechanac = models.DateField()
    cliente_telefono = models.CharField(max_length=45)
    cliente_email = models.CharField(max_length=45, blank=True, null=True)
    cliente_sexo = models.CharField(max_length=45, blank=True, null=True)
    cliente_direccion = models.CharField(max_length=245, blank=True, null=True)
    cliente_fecha = models.DateTimeField(default=timezone.now)
    usuario = models.OneToOneField('TblUsuario', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'tbl_cliente'


class TblDetEntrada(models.Model):
    det_entrada_id = models.AutoField(primary_key=True)
    det_entrada_cantidad = models.IntegerField()
    det_entrada_precio_costo = models.DecimalField(max_digits=8, decimal_places=2)
    det_entrada_sub_total = models.DecimalField(max_digits=8, decimal_places=2)
    # Gastos adicionales por unidad
    det_entrada_serv_log_not_con_igv = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    det_entrada_serv_log_not_sin_igv = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    det_entrada_tasa_dere_esta = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    det_entrada_acond = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    entrada = models.ForeignKey('TblEntrada', models.DO_NOTHING)
    prod = models.ForeignKey('TblProducto', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_det_entrada'


class TblDetEntradaVariante(models.Model):
    """Desglose de una línea de entrada por variante: cuántas unidades de cada color/talla llegaron."""
    det_entrada_var_id = models.AutoField(primary_key=True)
    det_entrada = models.ForeignKey('TblDetEntrada', models.DO_NOTHING)
    prod_var = models.ForeignKey('TblProductoVariante', models.DO_NOTHING)
    cantidad = models.IntegerField()

    class Meta:
        managed = False
        db_table = 'tbl_det_entrada_variante'
        unique_together = ('det_entrada', 'prod_var')


class TblDetFinanciamiento(models.Model):
    det_finan_id = models.AutoField(primary_key=True)
    det_finan_num_cuota = models.IntegerField()
    det_finan_monto_cuota = models.DecimalField(max_digits=7, decimal_places=2)
    det_finan_fch_pago_max = models.DateField()
    det_finan_fch_pago_realiza = models.DateField(blank=True, null=True)
    det_finan_estado_pago = models.CharField(max_length=9)
    det_finan_comprob_imagen = models.CharField(max_length=255, blank=True, null=True)   # nombre original; la imagen vive en tbl_comprobante_pago
    financia = models.ForeignKey('TblFinanciamiento', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_det_financiamiento'

    @property
    def url_comprobante(self):
        """URL del comprobante de pago de la cuota (vista `comprobante_cuota`) o '' si aún no tiene."""
        return reverse('comprobante_cuota', args=[self.det_finan_id]) if self.det_finan_comprob_imagen else ''


class TblDetSalida(models.Model):
    det_salida_id = models.AutoField(primary_key=True)
    det_salida_cantidad = models.IntegerField(blank=True, null=True)
    det_salida_precio_salida = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    det_salida_sub_total = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    prod = models.ForeignKey('TblProducto', models.DO_NOTHING)
    # Variante (color / talla) de la línea; NULL = producto sin variantes
    prod_var = models.ForeignKey('TblProductoVariante', models.DO_NOTHING, null=True, blank=True)
    salida = models.ForeignKey('TblSalida', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_det_salida'


class TblDetVenta(models.Model):
    det_venta_id = models.AutoField(primary_key=True)
    det_venta_cantidad = models.IntegerField()
    det_venta_precio_unitario = models.DecimalField(max_digits=8, decimal_places=2)
    det_venta_subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    det_venta_dcto = models.DecimalField(max_digits=8, decimal_places=2)
    det_venta_total = models.DecimalField(max_digits=8, decimal_places=2)
    det_venta_precio_costo = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    prod = models.ForeignKey('TblProducto', models.DO_NOTHING)
    # Variante (color / talla) de la línea; NULL = producto sin variantes
    prod_var = models.ForeignKey('TblProductoVariante', models.DO_NOTHING, null=True, blank=True)
    venta = models.ForeignKey('TblVenta', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_det_venta'


class TblEntrada(models.Model):
    entrada_id = models.AutoField(primary_key=True)
    entrada_fecha = models.DateTimeField()
    entrada_subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    entrada_costo_igv = models.DecimalField(max_digits=8, decimal_places=2)
    entrada_igv = models.DecimalField(max_digits=8, decimal_places=2)
    entrada_costo_total = models.DecimalField(max_digits=8, decimal_places=2)
    # Modo en que se digitó el precio (sql/entrada_modo_igv.sql): True = con IGV, False = sin IGV. Solo cambia cómo se muestra el detalle.
    entrada_precio_con_igv = models.BooleanField(default=False)
    entrada_num_doc = models.CharField(max_length=45)
    proveedor = models.ForeignKey('TblProveedor', models.DO_NOTHING)
    tipo_doc_almacen = models.ForeignKey('TblTipoDocAlmacen', models.DO_NOTHING)
    usuario = models.ForeignKey('TblUsuario', models.DO_NOTHING)
    # Anulación (sql/anular_compra.sql): la compra no se borra, se marca; su efecto en kardex y stock se revierte
    entrada_anulada = models.BooleanField(default=False)
    entrada_anulada_fecha = models.DateTimeField(blank=True, null=True)
    entrada_anulada_usuario = models.ForeignKey('TblUsuario', models.DO_NOTHING, related_name='entradas_anuladas', blank=True, null=True)
    entrada_anulada_motivo = models.CharField(max_length=200, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'tbl_entrada'


class TblFinanciamiento(models.Model):
    financia_id = models.AutoField(primary_key=True)
    financia_monto_financiado = models.DecimalField(max_digits=7, decimal_places=2)
    financia_numero_cuotas = models.IntegerField()
    financia_tasa_interes = models.DecimalField(max_digits=4, decimal_places=2)
    financia_total_interes = models.DecimalField(max_digits=7, decimal_places=2)
    financia_monto_total = models.DecimalField(max_digits=7, decimal_places=2)
    financia_fecha_registro = models.DateField()
    financia_estado = models.CharField(max_length=9)
    venta = models.ForeignKey('TblVenta', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_financiamiento'


class TblKardex(models.Model):
    kardex_fecha_mov = models.DateTimeField()
    kardex_cantidad_total_entrada = models.IntegerField(blank=True, null=True)
    kardex_ultimo_precio_entrada = models.DecimalField(max_digits=7, decimal_places=2, blank=True, null=True)
    kardex_cantidad_total_salida = models.IntegerField(blank=True, null=True)
    kardex_ultimo_precio_salida = models.DecimalField(max_digits=7, decimal_places=2, blank=True, null=True)  # Field renamed to remove unsuitable characters.
    kardex_stock_actual = models.IntegerField()
    kardex_precio_vigente = models.DecimalField(max_digits=7, decimal_places=2)
    kardex_costo_total_saldo = models.DecimalField(max_digits=8, decimal_places=2)
    kardex_stock_minimo = models.IntegerField()
    kardex_porcentaje_utilidad = models.DecimalField(max_digits=5, decimal_places=2)
    kardex_margen_base = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)  # margen elegido; el aplicado se redondea desde aquí
    prod = models.OneToOneField('TblProducto', models.DO_NOTHING, primary_key=True)

    class Meta:
        managed = False
        db_table = 'tbl_kardex'

    def precio_venta_con_margen(self, margen):
        """Precio de venta (con IGV) para un margen dado, sobre el costo del kardex.

        El costo del kardex es el costo neto SIN IGV.
        precio sin IGV = costo / (1 - margen/100); precio final = precio sin IGV * 1.18
        Con margen 20%: precio = costo / 0.80 * 1.18
        """
        costo = float(self.kardex_precio_vigente or 0)
        margen = float(margen or 0)
        if margen >= 100:
            return 0.0
        return round(costo / (1 - margen / 100) * 1.18, 2)

    @property
    def precio_venta(self):
        return self.precio_venta_con_margen(self.kardex_porcentaje_utilidad)


class VwPrecioVentaVigencia(models.Model):
    """Vista sobre tbl_kardex_historial; fecha_fin = inicio del siguiente periodo (NULL = vigente)."""
    hist_id = models.IntegerField(primary_key=True)
    prod = models.ForeignKey('TblProducto', models.DO_NOTHING, db_constraint=False)
    hist_costo = models.DecimalField(max_digits=7, decimal_places=2)
    hist_margen = models.DecimalField(max_digits=5, decimal_places=2)
    hist_precio_venta = models.DecimalField(max_digits=9, decimal_places=2)
    hist_stock = models.IntegerField()
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'vw_precio_venta_vigencia'


class TblMetodoPago(models.Model):
    metodo_pago_id = models.AutoField(primary_key=True)
    metodo_pago_descrip = models.CharField(max_length=45)

    class Meta:
        managed = False
        db_table = 'tbl_metodo_pago'


class TblSecuenciaCodigo(models.Model):
    """Último número usado del código interno por prefijo (MOT, ACC, PRD)."""
    prefijo = models.CharField(max_length=10, primary_key=True)
    ultimo = models.IntegerField(default=0)

    class Meta:
        managed = False
        db_table = 'tbl_secuencia_codigo'


# Prefijo del código interno según el grupo del producto (otro grupo -> PRD)
PREFIJOS_CODIGO_INTERNO = {'MOTOCICLETA': 'MOT', 'ACCESORIO': 'ACC'}


def generar_codigo_interno(grupo):
    """Siguiente código interno del grupo (MOT-0001, ACC-0001...). Bloquea la fila de la secuencia, así que
    dos altas simultáneas no repiten número. Debe llamarse dentro de la transacción que guarda el producto."""
    prefijo = PREFIJOS_CODIGO_INTERNO.get(grupo, 'PRD')
    secuencia, _ = TblSecuenciaCodigo.objects.select_for_update().get_or_create(prefijo=prefijo)
    secuencia.ultimo += 1
    secuencia.save(update_fields=['ultimo'])
    return f'{prefijo}-{secuencia.ultimo:04d}'


class TblProducto(models.Model):
    prod_id = models.AutoField(primary_key=True)
    prod_grupo = models.CharField(max_length=45)  # MOTOCICLETA / ACCESORIO (antes prod_tipo)
    prod_tipo = models.CharField(max_length=45)  # MOTOCICLETA / CASCO / GUANTE... (antes prod_codigo)
    # Código interno único y automático (MOT-0001, ACC-0001...); se asigna al guardar si viene vacío
    prod_codigo_interno = models.CharField(max_length=30, unique=True, blank=True)
    # Qué características diferencian el stock del producto (ver TblProductoVariante). Motos: siempre color.
    prod_usa_color = models.BooleanField(default=False)
    prod_usa_talla = models.BooleanField(default=False)
    prod_modelo = models.CharField(max_length=45)
    prod_motor = models.CharField(max_length=100, blank=True, null=True)  # breve descripción del motor
    prod_categoria = models.CharField(max_length=45, blank=True, null=True)
    prod_marca = models.CharField(max_length=45)
    prod_aniofabricacion = models.CharField(max_length=10, blank=True, null=True)
    prod_cilindrada = models.CharField(max_length=6, blank=True, null=True)
    prod_potencia = models.CharField(max_length=40, blank=True, null=True)
    prod_freno_delantero = models.CharField(max_length=200, blank=True, null=True)
    prod_freno_posterior = models.CharField(max_length=200, blank=True, null=True)
    prod_neumatico_delantero = models.CharField(max_length=45, blank=True, null=True)
    prod_neumatico_posterior = models.CharField(max_length=45, blank=True, null=True)
    prod_suspension_delantera = models.CharField(max_length=145, blank=True, null=True)
    prod_suspension_posterior = models.CharField(max_length=145, blank=True, null=True)
    prod_rendimiento_galon = models.CharField(max_length=10, blank=True, null=True)
    prod_certificacion = models.CharField(max_length=100, blank=True, null=True)
    prod_material = models.CharField(max_length=145, blank=True, null=True)
    prod_descripcion = models.TextField(blank=True, null=True)
    prod_fecha_registro = models.DateTimeField()
    prod_estado = models.BooleanField(default=True)
    prod_imagen = models.CharField(max_length=255)

    class Meta:
        managed = False
        db_table = 'tbl_producto'

    @property
    def prod_nombre(self):
        """Nombre para mostrar: TIPO MARCA MODELO. Ya no es una columna (se eliminó prod_nombre); la propiedad conserva
        el nombre para las plantillas. No sirve en consultas: ordenar por prod_tipo, prod_marca, prod_modelo."""
        return ' '.join(p for p in (self.prod_tipo, self.prod_marca, self.prod_modelo) if p)

    @property
    def url_imagen(self):
        """URL de la foto principal. Depende solo del id: la vista `imagen_producto` entrega la portada guardada en MySQL
        (tbl_imagen, tipo PORTADA) o, si el producto aún no la tiene allí, el archivo antiguo de staticfiles/tienda/img."""
        return reverse('imagen_producto', args=[self.prod_id])

    @property
    def url_miniatura(self):
        """Igual que url_imagen, pero con la miniatura (400 px) cuando existe: para tarjetas y listados."""
        return self.url_imagen + '?m=1'

    def save(self, *args, **kwargs):
        # El código se asigna junto con el INSERT: si falla el guardado, el número no se consume
        with transaction.atomic():
            if not self.prod_codigo_interno:
                self.prod_codigo_interno = generar_codigo_interno(self.prod_grupo)
                if 'update_fields' in kwargs and kwargs['update_fields'] is not None:
                    kwargs['update_fields'] = list(kwargs['update_fields']) + ['prod_codigo_interno']
            super().save(*args, **kwargs)


class TblProductoSerie(models.Model):
    prod_ser_id = models.AutoField(primary_key=True)
    # Motos: VIN de 17 caracteres. Accesorios: código de serie de largo variable. Único en toda la tabla.
    prod_ser_nro_chasis = models.CharField(max_length=40, unique=True)
    # Solo motos; NULL en accesorios y en series anteriores a este campo.
    prod_ser_nro_motor = models.CharField(max_length=20, blank=True, null=True)
    # Color de la moto (variante). NULL en las series anteriores a las variantes: se les asigna desde "Distribuir stock".
    prod_var = models.ForeignKey('TblProductoVariante', models.DO_NOTHING, null=True, blank=True)
    prod_ser_estado = models.IntegerField()
    prod_ser_fecha_sit = models.DateTimeField()
    det_entrada = models.ForeignKey('TblDetEntrada', models.DO_NOTHING)
    det_salida = models.ForeignKey('TblDetSalida', models.DO_NOTHING, null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'tbl_producto_serie'


class TblProductoImagen(models.Model):
    """Fotos de un producto guardadas en MySQL, ya procesadas (tienda/imagenes.py). FK real a tbl_producto (ON DELETE CASCADE).
    prod_img_principal = 1: la foto principal (portada, una por producto: lo garantiza un índice único). 0: foto de la galería
    (hasta MAX_GALERIA por producto, en prod_img_orden). prod_img_nombre es el nombre original del archivo (respaldo).
    La columna virtual prod_img_portada_uk (solo sirve al índice único) no está en el modelo."""
    MAX_GALERIA = 5

    prod_img_id = models.AutoField(primary_key=True)
    prod_img_nombre = models.CharField(max_length=255)
    prod_img_datos = models.BinaryField()
    prod_img_miniatura = models.BinaryField(blank=True, null=True)
    prod_img_mime = models.CharField(max_length=30, default='image/webp')
    prod_img_hash = models.CharField(max_length=32)
    prod_img_orden = models.IntegerField(default=0)
    prod_img_estado = models.BooleanField(default=True)
    prod_img_principal = models.BooleanField(default=False)
    prod_img_alt = models.CharField(max_length=120, blank=True, null=True)
    prod_img_fecha = models.DateTimeField(default=timezone.now)
    prod = models.ForeignKey('TblProducto', models.CASCADE)

    class Meta:
        managed = False
        db_table = 'tbl_producto_imagen'
        ordering = ['prod_img_orden', 'prod_img_id']

    @classmethod
    def portada(cls, prod_id):
        """Foto principal de un producto (sin cargar los bytes) o None."""
        return cls.objects.filter(prod_id=prod_id, prod_img_principal=True).defer('prod_img_datos', 'prod_img_miniatura').first()

    @classmethod
    def galeria(cls, prod_id, solo_activas=True):
        """Fotos de galería de un producto, en su orden (sin cargar los bytes de la imagen)."""
        filas = cls.objects.filter(prod_id=prod_id, prod_img_principal=False)
        if solo_activas:
            filas = filas.filter(prod_img_estado=True)
        return filas.defer('prod_img_datos', 'prod_img_miniatura')


class TblOpcion(models.Model):
    """Listas configurables (Configuración → Variables): tipos, marcas (cada una de un tipo), colores, tallas y categorías.
    Los productos guardan el NOMBRE como texto, así que las opciones no se renombran ni se borran: solo se desactivan."""
    TIPO, MARCA, COLOR, TALLA, CATEGORIA = 'TIPO', 'MARCA', 'COLOR', 'TALLA', 'CATEGORIA'
    LISTAS = [TIPO, MARCA, COLOR, TALLA, CATEGORIA]
    # Tipo de sistema: agrupa las marcas de motos; no se desactiva ni se ofrece como tipo de accesorio
    TIPO_MOTOCICLETA = 'MOTOCICLETA'

    opcion_id = models.AutoField(primary_key=True)
    opcion_lista = models.CharField(max_length=20)
    opcion_nombre = models.CharField(max_length=45)
    opcion_padre = models.ForeignKey('self', models.DO_NOTHING, null=True, blank=True, related_name='hijas')
    opcion_orden = models.IntegerField(default=0)
    opcion_estado = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = 'tbl_opcion'
        ordering = ['opcion_orden', 'opcion_nombre']

    def __str__(self):
        return self.opcion_nombre

    @classmethod
    def nombres(cls, lista, solo_activas=True):
        """Nombres de una lista en su orden (sin marcas: usar marcas_por_tipo)."""
        filas = cls.objects.filter(opcion_lista=lista)
        if solo_activas:
            filas = filas.filter(opcion_estado=True)
        return list(filas.values_list('opcion_nombre', flat=True))

    @classmethod
    def marcas_por_tipo(cls, solo_activas=True):
        """{tipo: [marcas]} en su orden; con solo_activas, el tipo también debe estar activo."""
        filas = cls.objects.filter(opcion_lista=cls.MARCA).select_related('opcion_padre')
        if solo_activas:
            filas = filas.filter(opcion_estado=True, opcion_padre__opcion_estado=True)
        resultado = {}
        for marca in filas:
            resultado.setdefault(marca.opcion_padre.opcion_nombre, []).append(marca.opcion_nombre)
        return resultado


def codigo_variante(codigo_producto, color='', talla=''):
    """<codigo_interno>[-<COLOR>][-<TALLA>], p. ej. ACC-0007-ROJO-M. En el color, espacios y guiones pasan a '_' (el guion separa
    las partes del código) y se quitan las tildes."""
    partes = [codigo_producto]
    if color:
        sin_tildes = unicodedata.normalize('NFKD', color).encode('ascii', 'ignore').decode()
        partes.append(re.sub(r'[^A-Z0-9_]', '', re.sub(r'[ \-]', '_', sin_tildes.upper())))
    if talla:
        partes.append(talla)
    return '-'.join(p for p in partes if p)


class TblProductoVariante(models.Model):
    """Una fila por combinación color/talla de un producto (antes tbl_producto_talla). '' = el producto no usa esa característica.
    Las variantes no se borran: se desactivan (prod_var_estado)."""
    prod_var_id = models.AutoField(primary_key=True)
    prod = models.ForeignKey('TblProducto', models.DO_NOTHING)
    prod_var_color = models.CharField(max_length=40, blank=True, default='')
    prod_var_talla = models.CharField(max_length=10, blank=True, default='')
    prod_var_codigo = models.CharField(max_length=80, unique=True, blank=True)
    # Contador de stock por variante: lo moverán las entradas y ventas en la Fase 2. Hoy solo lo descuenta la venta online.
    prod_var_stock = models.IntegerField(default=0)
    prod_var_estado = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = 'tbl_producto_variante'
        unique_together = ('prod', 'prod_var_color', 'prod_var_talla')

    def __str__(self):
        return self.prod_var_codigo

    def save(self, *args, **kwargs):
        if not self.prod_var_codigo:
            self.prod_var_codigo = codigo_variante(self.prod.prod_codigo_interno, self.prod_var_color, self.prod_var_talla)
        super().save(*args, **kwargs)


class TblProveedor(models.Model):
    proveedor_id = models.AutoField(primary_key=True)
    proveedor_nombre = models.CharField(max_length=100)
    proveedor_ruc = models.CharField(max_length=45)
    proveedor_telefono = models.CharField(max_length=45)
    proveedor_direccion = models.CharField(max_length=255)
    proveedor_email = models.CharField(max_length=255)
    proveedor_dpto = models.CharField(max_length=100, blank=True, null=True)
    proveedor_prov = models.CharField(max_length=100, blank=True, null=True)
    proveedor_dsto = models.CharField(max_length=100, blank=True, null=True)
    proveedor_contacto = models.CharField(max_length=100, blank=True, null=True)
    proveedor_cta_bco = models.TextField(blank=True, null=True)
    proveedor_suministro = models.CharField(max_length=255, blank=True, null=True)
    proveedor_descripcion = models.TextField(blank=True, null=True)
    proveedor_fecha = models.DateTimeField(default=timezone.now)
    proveedor_estado = models.BooleanField(default=True)

    @property
    def ubicacion(self):
        """Distrito - Provincia - Departamento (omite los vacíos)."""
        partes = [self.proveedor_dsto, self.proveedor_prov, self.proveedor_dpto]
        return ' - '.join(p.strip() for p in partes if p and p.strip())

    class Meta:
        managed = False
        db_table = 'tbl_proveedor'


class TblSalida(models.Model):
    salida_id = models.AutoField(primary_key=True)
    salida_fecha = models.DateTimeField()
    salida_subtotal = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    salida_costo_igv = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    salida_igv = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    salida_costo_total = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    salida_num_doc = models.CharField(max_length=45)
    salida_motivo = models.CharField(max_length=200, blank=True, null=True)
    salida_eliminado = models.BooleanField(default=False)
    salida_online = models.BooleanField(default=False)
    salida_online_entregado = models.BooleanField(default=False)
    tipo_doc_almacen = models.ForeignKey('TblTipoDocAlmacen', models.DO_NOTHING)
    venta = models.ForeignKey('TblVenta', models.DO_NOTHING, null=True, blank=True)
    usuario = models.ForeignKey('TblUsuario', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_salida'


class TblTipoDocAlmacen(models.Model):
    tipo_doc_almacen_id = models.AutoField(primary_key=True)
    tipo_doc_almacen_descripcion = models.CharField(max_length=45)
    tipo_doc_almacen_tipo = models.CharField(max_length=45)

    class Meta:
        managed = False
        db_table = 'tbl_tipo_doc_almacen'


class TblTipoUsuario(models.Model):
    tipo_usuario_id = models.AutoField(primary_key=True)
    tipo_usuario_descrip = models.CharField(max_length=45)

    class Meta:
        managed = False
        db_table = 'tbl_tipo_usuario'

    def __str__(self):
        return self.tipo_usuario_descrip

class TblUsuario(AbstractUser):
    id = models.AutoField(primary_key=True, db_column='usuario_id')
    username = models.CharField(max_length=150, unique=True, verbose_name='Nombre de usuario', db_column='usuario_nombreusuario')
    password = models.CharField(max_length=255, verbose_name='Contraseña', db_column='usuario_password')  # <- Aquí lo conectas

    last_login = models.DateTimeField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)

    usuario_nrodocumento = models.CharField(max_length=45)
    usuario_tipodocumento = models.CharField(max_length=45)
    usuario_nombre = models.CharField(max_length=45)
    usuario_paterno = models.CharField(max_length=45)
    usuario_materno = models.CharField(max_length=45)
    usuario_fechanac = models.DateField()
    usuario_email = models.CharField(max_length=255)
    usuario_sexo = models.CharField(max_length=45)
    usuario_direccion = models.CharField(max_length=255)
    usuario_cambiopwd = models.BooleanField(default=False)
    tipo_usuario = models.ForeignKey('TblTipoUsuario', on_delete=models.DO_NOTHING)
    cargo = models.ForeignKey('TblCargo', on_delete=models.DO_NOTHING)

    class Meta:
        db_table = 'tbl_usuario'
        managed = False 

    def __str__(self):
        return self.username


class TblVenta(models.Model):
    venta_id = models.AutoField(primary_key=True)
    venta_fecha_venta = models.DateTimeField()
    venta_tipo_comprobante = models.CharField(max_length=7)
    venta_monto_efectivo = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    venta_monto_transferencia = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    venta_comprob_transferencia = models.CharField(max_length=255, blank=True, null=True)   # nombre original; la imagen vive en tbl_comprobante_pago
    venta_subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    venta_costo_igv = models.DecimalField(max_digits=8, decimal_places=2)
    venta_igv = models.DecimalField(max_digits=8, decimal_places=2)
    venta_total = models.DecimalField(max_digits=8, decimal_places=2)
    venta_nro_documento = models.CharField(max_length=45)
    venta_cliente_ruc = models.CharField(max_length=45, blank=True, null=True)
    venta_cliente_ruc_razon_social = models.CharField(max_length=245, blank=True, null=True)
    venta_cliente_ruc_direccion = models.CharField(max_length=245, blank=True, null=True)
    venta_cliente_ruc_telefono = models.CharField(max_length=45, blank=True, null=True)
    venta_cliente_ruc_correo = models.CharField(max_length=245, blank=True, null=True)
    # venta_eliminado = venta ANULADA (sql/anular_venta.sql): dashboard y reportes ya la excluyen
    venta_eliminado = models.BooleanField(default=False)
    venta_anulada_fecha = models.DateTimeField(blank=True, null=True)
    venta_anulada_usuario = models.ForeignKey('TblUsuario', models.DO_NOTHING, related_name='ventas_anuladas', blank=True, null=True)
    venta_anulada_motivo = models.CharField(max_length=200, blank=True, null=True)
    venta_online = models.BooleanField(default=False)
    venta_online_entregado = models.BooleanField(default=False)
    # Venta online con Mercado Pago (sql/venta_pago_mp.sql). venta_pago_id es único: un pago = una venta.
    # La comisión se guarda SIN IGV (la utilidad neta la resta); su IGV es crédito fiscal y no reduce la utilidad.
    venta_pago_id = models.CharField(max_length=30, unique=True, blank=True, null=True)
    venta_comision = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    venta_comision_igv = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    cliente = models.ForeignKey(TblCliente, models.DO_NOTHING)
    usuario = models.ForeignKey(TblUsuario, models.DO_NOTHING)
    metodo_pago = models.ForeignKey(TblMetodoPago, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'tbl_venta'

    @property
    def url_comprobante(self):
        """URL del comprobante de transferencia de la venta (vista `comprobante_venta`) o '' si no tiene."""
        return reverse('comprobante_venta', args=[self.venta_id]) if self.venta_comprob_transferencia else ''


class TblComprobantePago(models.Model):
    """Comprobante de pago guardado en MySQL, ya procesado (tienda/imagenes.py, tipo COMPROBANTE). FK real a UNA de dos tablas:
    la venta (comprobante de transferencia) o la cuota de financiamiento (comprobante de pago). Datos privados: se sirven con sesión."""
    comprobante_id = models.AutoField(primary_key=True)
    venta = models.OneToOneField('TblVenta', models.CASCADE, blank=True, null=True, related_name='comprobante')
    det_finan = models.OneToOneField('TblDetFinanciamiento', models.CASCADE, blank=True, null=True, related_name='comprobante')
    comprobante_nombre = models.CharField(max_length=255)
    comprobante_datos = models.BinaryField()
    comprobante_miniatura = models.BinaryField(blank=True, null=True)
    comprobante_mime = models.CharField(max_length=30, default='image/webp')
    comprobante_hash = models.CharField(max_length=32)
    comprobante_fecha = models.DateTimeField(default=timezone.now)
    comprobante_usuario = models.ForeignKey('TblUsuario', models.SET_NULL, blank=True, null=True, related_name='comprobantes_subidos')

    class Meta:
        managed = False
        db_table = 'tbl_comprobante_pago'

    @classmethod
    def guardar(cls, procesada, nombre, usuario=None, venta=None, cuota=None):
        """Guarda (o reemplaza) el comprobante de UNA venta o de UNA cuota (exactamente uno de los dos: MySQL no permite
        declararlo como CHECK). `procesada` es lo que devuelve procesar_imagen(archivo, 'COMPROBANTE'). Va dentro de la transacción
        de quien lo llama."""
        if (venta is None) == (cuota is None):
            raise ValueError('Indica la venta o la cuota, solo una.')
        destino = {'venta': venta} if venta is not None else {'det_finan': cuota}
        cls.objects.filter(**destino).delete()
        return cls.objects.create(
            comprobante_nombre=(nombre or '')[:255], comprobante_datos=procesada['datos'],
            comprobante_miniatura=procesada['miniatura'], comprobante_mime=procesada['mime'],
            comprobante_hash=procesada['hash'], comprobante_usuario=usuario, **destino,
        )


class TblImagen(models.Model):
    """Banners del carrusel del inicio del catálogo (Configuración → Imágenes), guardados en MySQL y ya procesados
    (tienda/imagenes.py). Las fotos de los productos viven en TblProductoImagen (tbl_producto_imagen, con FK a tbl_producto)."""
    MAX_CARRUSEL = 10

    imagen_id = models.AutoField(primary_key=True)
    imagen_datos = models.BinaryField()
    imagen_mime = models.CharField(max_length=30, default='image/webp')
    imagen_hash = models.CharField(max_length=32)
    imagen_orden = models.IntegerField(default=0)
    imagen_estado = models.BooleanField(default=True)
    imagen_enlace = models.CharField(max_length=255, blank=True, null=True)
    imagen_alt = models.CharField(max_length=120, blank=True, null=True)
    imagen_fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = 'tbl_imagen'
        ordering = ['imagen_orden', 'imagen_id']

    @classmethod
    def carrusel_activo(cls):
        """Banners activos del carrusel del inicio, en su orden (sin cargar los bytes de la imagen)."""
        return cls.objects.filter(imagen_estado=True).defer('imagen_datos')