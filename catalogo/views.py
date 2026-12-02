from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, HttpResponseNotModified, HttpResponseRedirect, Http404, JsonResponse, HttpRequest
from django.templatetags.static import static
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from tienda.models import TblProducto, TblKardex, TblUsuario, TblCliente, TblTipoUsuario, TblCargo, TblProductoVariante, TblVenta, TblMetodoPago, TblDetVenta, TblSalida, TblTipoDocAlmacen, TblDetSalida
from tienda.variantes import orden_talla, resolver_variante, descontar_stock
from tienda.models import TblOpcion, TblImagen, TblProductoImagen
from django.db.models import Q, Sum
from django.db import transaction, connection
from django.contrib.auth import update_session_auth_hash, logout, get_user_model, authenticate, login
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from utils.email import send_mail_api
from utils.pdf_venta import preparar_detalle_pdf, ruta_logo_pdf
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.template.loader import render_to_string
from xhtml2pdf import pisa
from num2words import num2words
from io import BytesIO
from functools import wraps
import datetime
import random
import requests
import re
import string
import os
import json
import traceback
import mercadopago
import uuid
from decimal import Decimal
from django.db import IntegrityError
import io
import smtplib
import base64

User = get_user_model()

def logout_no_cliente(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if request.user.is_authenticated:
            tipo = getattr(request.user.tipo_usuario, 'tipo_usuario_descrip', '').upper()
            if tipo != 'CLIENTE':
                logout(request)
        return view_func(request, *args, **kwargs)
    return _wrapped_view

def _populares(grupo, cantidad=4):
    """Los productos activos con kardex más vendidos del grupo (ventas no anuladas).
    Si hay menos vendidos que `cantidad`, se completa con los registrados más recientemente."""
    vendidos = (TblDetVenta.objects
                .filter(prod__prod_grupo=grupo, prod__prod_estado=True, venta__venta_eliminado=False)
                .values('prod_id').annotate(total=Sum('det_venta_cantidad')).order_by('-total', 'prod_id'))
    orden = [v['prod_id'] for v in vendidos]
    base = TblProducto.objects.filter(prod_grupo=grupo, prod_estado=True, tblkardex__isnull=False).select_related('tblkardex')
    por_id = {p.prod_id: p for p in base.filter(prod_id__in=orden)}
    productos = [por_id[i] for i in orden if i in por_id][:cantidad]
    if len(productos) < cantidad:
        faltan = cantidad - len(productos)
        productos += list(base.exclude(prod_id__in=[p.prod_id for p in productos]).order_by('-prod_id')[:faltan])

    colores = {}
    if grupo == 'ACCESORIO':
        for prod_id, color in (TblProductoVariante.objects.filter(prod__in=productos, prod_var_estado=True)
                               .exclude(prod_var_color='').values_list('prod_id', 'prod_var_color')
                               .distinct().order_by('prod_var_color')):
            colores.setdefault(prod_id, []).append(color)

    return [{
        'id': p.prod_id,
        'marca': p.prod_marca,
        'modelo': p.prod_modelo,
        'motor': p.prod_motor,
        'colores': ', '.join(colores.get(p.prod_id, [])),
        'precio': p.tblkardex.precio_venta,
        'imagen': p.url_miniatura,
    } for p in productos]


@logout_no_cliente
def inicio(request):
    """
    Renderiza la página de inicio del catálogo.
    """
    return render(request, 'catalogo/inicio.html', {
        'carrusel': list(TblImagen.carrusel_activo()),   # banners subidos en Configuración → Imágenes (vacío: se usan los de respaldo)
        'motos_populares': _populares('MOTOCICLETA'),
        'accesorios_populares': _populares('ACCESORIO'),
    })


def imagen_servir(request, imagen_id):
    """Sirve un banner del carrusel guardado en MySQL (tbl_imagen). Público. Con ETag + Cache-Control el navegador no lo vuelve
    a descargar. Las fotos de producto se sirven con `imagen_producto` (portada) e `imagen_producto_foto` (galería)."""
    try:
        imagen = TblImagen.objects.only('imagen_hash', 'imagen_mime', 'imagen_datos').get(pk=imagen_id)
    except TblImagen.DoesNotExist:
        raise Http404('La imagen no existe.')
    etag = f'"{imagen.imagen_hash}"'
    if request.headers.get('If-None-Match') == etag:
        respuesta = HttpResponseNotModified()
    else:
        respuesta = HttpResponse(bytes(imagen.imagen_datos), content_type=imagen.imagen_mime)
    respuesta['ETag'] = etag
    respuesta['Cache-Control'] = 'public, max-age=86400'
    return respuesta


def imagen_producto_foto(request, foto_id):
    """Foto de la galería de un producto (tbl_producto_imagen). ?m=1 devuelve la miniatura. La URL lleva ?v=<hash> en las páginas,
    así que se puede cachear un día; el ETag cubre el resto."""
    miniatura = request.GET.get('m') == '1'
    foto = (TblProductoImagen.objects.filter(pk=foto_id, prod_img_estado=True)
            .defer('prod_img_datos', 'prod_img_miniatura').first())
    if foto is None:
        raise Http404('La imagen no existe.')
    etag = f'"{foto.prod_img_hash}{"-m" if miniatura else ""}"'
    if request.headers.get('If-None-Match') == etag:
        respuesta = HttpResponseNotModified()
    else:
        contenido = None
        if miniatura:
            contenido = TblProductoImagen.objects.filter(pk=foto.pk).values_list('prod_img_miniatura', flat=True).first()
        if not contenido:   # sin miniatura se entrega la imagen completa
            contenido = TblProductoImagen.objects.filter(pk=foto.pk).values_list('prod_img_datos', flat=True).first()
        respuesta = HttpResponse(bytes(contenido), content_type=foto.prod_img_mime)
    respuesta['ETag'] = etag
    respuesta['Cache-Control'] = 'public, max-age=86400'
    return respuesta


def imagen_producto(request, prod_id):
    """Foto principal de un producto. La URL depende solo del id: sirve la portada guardada en MySQL (tbl_producto_imagen,
    prod_img_principal = 1); si el producto aún no la tiene allí, redirige al archivo antiguo de staticfiles/tienda/img (prod_imagen).
    ?m=1 devuelve la miniatura. Se revalida con ETag en cada visita (304 si no cambió) porque la URL no cambia al reemplazar la foto."""
    miniatura = request.GET.get('m') == '1'
    portada = TblProductoImagen.portada(prod_id)
    if portada is None:
        nombre = TblProducto.objects.filter(pk=prod_id).values_list('prod_imagen', flat=True).first()
        if not nombre:
            raise Http404('El producto no tiene imagen.')
        respuesta = HttpResponseRedirect(static('tienda/img/' + nombre))
        respuesta['Cache-Control'] = 'public, max-age=300'
        return respuesta

    etag = f'"{portada.prod_img_hash}{"-m" if miniatura else ""}"'
    if request.headers.get('If-None-Match') == etag:
        respuesta = HttpResponseNotModified()
    else:
        contenido = None
        if miniatura:
            contenido = TblProductoImagen.objects.filter(pk=portada.pk).values_list('prod_img_miniatura', flat=True).first()
        if not contenido:   # sin miniatura se entrega la imagen completa
            contenido = TblProductoImagen.objects.filter(pk=portada.pk).values_list('prod_img_datos', flat=True).first()
        respuesta = HttpResponse(bytes(contenido), content_type=portada.prod_img_mime)
    respuesta['ETag'] = etag
    respuesta['Cache-Control'] = 'no-cache'
    return respuesta


def buscar_productos(request):
    """Sugerencias del buscador del encabezado: motos y accesorios cuya marca, modelo o tipo contengan el texto."""
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'resultados': []})

    filtro = Q()
    for palabra in q.split()[:4]:  # cada palabra debe aparecer en marca, modelo o tipo
        filtro &= Q(prod_marca__icontains=palabra) | Q(prod_modelo__icontains=palabra) | Q(prod_tipo__icontains=palabra)
    productos = (TblProducto.objects.filter(filtro, prod_estado=True, tblkardex__isnull=False)
                 .select_related('tblkardex').order_by('prod_grupo', 'prod_marca', 'prod_modelo')[:8])

    resultados = [{
        'grupo': 'Moto' if p.prod_grupo == 'MOTOCICLETA' else 'Accesorio',
        'marca': p.prod_marca,
        'modelo': p.prod_modelo,
        'precio': p.tblkardex.precio_venta,
        'imagen': p.url_miniatura,
        'url': reverse('detalle_moto' if p.prod_grupo == 'MOTOCICLETA' else 'detalle_accesorio', args=[p.prod_id]),
    } for p in productos]
    return JsonResponse({'resultados': resultados})

class ErrorEnvioCorreo(Exception):
    """El correo no salió: la operación que lo requería se revierte."""


def _consultas_excedidas(request, prefijo, maximo=15):
    """Límite de consultas por hora y por IP a los servicios de Factiliza (DNI/RUC) desde pantallas públicas: protege la cuota
    del API y evita barridos de documentos. Cuenta esta consulta; devuelve True si ya se superó el máximo."""
    ip = (request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
          or request.META.get('REMOTE_ADDR', ''))
    clave = f'{prefijo}:{ip}'
    consultas = cache.get(clave, 0)
    if consultas >= maximo:
        return True
    cache.set(clave, consultas + 1, 3600)
    return False


def consultar_dni_registro(request):
    """Autocompleta nombre y apellidos en el registro público consultando el DNI en Factiliza.
    Es público (el visitante aún no tiene cuenta): devuelve solo nombre, apellidos y dirección
    (`direccion_completa` de Factiliza) y limita las consultas por IP para no agotar la cuota del API
    ni permitir barridos de DNIs. También lo usa el modal "Completa tus datos" del carrito."""
    dni = (request.GET.get('dni') or '').strip()
    if not (dni.isdigit() and len(dni) == 8):
        return JsonResponse({'success': False, 'error': 'El DNI debe tener 8 dígitos.'})

    if _consultas_excedidas(request, 'consulta_dni_registro'):  # por hora
        return JsonResponse({'success': False, 'error': 'Demasiadas consultas. Completa tus datos manualmente o inténtalo más tarde.'}, status=429)

    try:
        response = requests.get(f"https://api.factiliza.com/v1/dni/info/{dni}",
                                headers={'Authorization': f'Bearer {settings.FACTILIZA_TOKEN}'}, timeout=10)
        if response.status_code != 200:
            return JsonResponse({'success': False, 'error': 'No encontramos ese DNI. Completa tus datos manualmente.'})
        data = response.json().get('data') or {}
        return JsonResponse({
            'success': True,
            'nombres': data.get('nombres'),
            'apellido_paterno': data.get('apellido_paterno'),
            'apellido_materno': data.get('apellido_materno'),
            'direccion': data.get('direccion_completa') or data.get('direccion'),
        })
    except Exception:
        return JsonResponse({'success': False, 'error': 'No pudimos consultar el DNI. Completa tus datos manualmente.'})


def _factiliza_ruc(ruc):
    """Razón social y dirección de un RUC según Factiliza: {'ruc', 'razon_social', 'direccion'}, o None si no se encuentra o el
    servicio no responde. Cachea una hora por RUC (los datos casi no cambian y así no se gasta cuota del API)."""
    clave = f'factiliza_ruc:{ruc}'
    datos = cache.get(clave)
    if datos is not None:
        return datos
    try:
        respuesta = requests.get(f'https://api.factiliza.com/v1/ruc/info/{ruc}',
                                 headers={'Authorization': f'Bearer {settings.FACTILIZA_TOKEN}'}, timeout=10)
        if respuesta.status_code != 200:
            return None
        data = respuesta.json().get('data') or {}
    except (requests.RequestException, ValueError):
        return None
    razon_social = (data.get('nombre_o_razon_social') or '').strip()
    if not razon_social:
        return None
    datos = {
        'ruc': ruc,
        'razon_social': razon_social,
        'direccion': (data.get('direccion_completa') or data.get('direccion') or '').strip(),
    }
    cache.set(clave, datos, 3600)
    return datos


def consultar_ruc_carrito(request):
    """Autocompleta razón social y dirección al pedir factura en el carrito (visitantes y clientes con sesión).
    Público y con límite por IP, como la consulta de DNI."""
    ruc = (request.GET.get('ruc') or '').strip()
    if not (ruc.isdigit() and len(ruc) == 11):
        return JsonResponse({'success': False, 'error': 'El RUC debe tener 11 dígitos.'})

    if cache.get(f'factiliza_ruc:{ruc}') is None and _consultas_excedidas(request, 'consulta_ruc_carrito'):
        return JsonResponse({'success': False, 'error': 'Demasiadas consultas. Inténtalo más tarde.'}, status=429)

    datos = _factiliza_ruc(ruc)
    if datos is None:
        return JsonResponse({'success': False, 'error': 'No encontramos ese RUC. Verifica el número.'})
    return JsonResponse({'success': True, 'razon_social': datos['razon_social'], 'direccion': datos['direccion']})


def validar_documento_cliente(request):
    documento = request.GET.get('documento')
    existe = TblCliente.objects.filter(cliente_nrodocumento=documento).exists()
    return JsonResponse({'existe': existe})

def validar_email_cliente(request):
    email = request.GET.get('email')
    existeEmail = TblCliente.objects.filter(cliente_email=email).exists() if email else False

    return JsonResponse({'existeEmail': existeEmail})


def registro_cliente(request):
    # Generar contraseña aleatoria
    def generar_contrasena():
        return ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        paterno = request.POST.get('paterno')
        materno = request.POST.get('materno')
        correo = request.POST.get('correo')
        telefono = request.POST.get('telefono')
        tipo_documento = request.POST.get('tipo_documento')
        documento = request.POST.get('documento')
        direccion = request.POST.get('direccion')
        nacimiento = request.POST.get('nacimiento')
        sexo = request.POST.get('sexo')
        contrasena = generar_contrasena()

        # La fecha de nacimiento no puede ser futura ni de hace más de 110 años (el navegador ya lo valida; aquí se refuerza)
        try:
            fecha_nac = datetime.date.fromisoformat(nacimiento or '')
        except ValueError:
            return JsonResponse({'error': 'Ingresa una fecha de nacimiento válida.'}, status=400)
        hoy = timezone.localdate()
        if fecha_nac > hoy or fecha_nac < hoy.replace(year=hoy.year - 110, day=min(hoy.day, 28)):
            return JsonResponse({'error': 'Ingresa una fecha de nacimiento válida.'}, status=400)

        # Documento, correo y teléfono no pueden pertenecer a otra cuenta
        duplicado = _duplicados_cliente(tipo_documento, documento, correo, telefono)
        if duplicado:
            return JsonResponse({'error': duplicado}, status=409)

        try:
            # Obtener tipo de usuario y cargo predeterminado para clientes
            tipo_cliente = TblTipoUsuario.objects.get(tipo_usuario_descrip__iexact='cliente')
            cargo_nulo = TblCargo.objects.get(cargo_emp_descrip__iexact='Sin_cargo')

            # Si el correo no sale, se deshace el alta: el cliente no puede quedar creado sin recibir su contraseña
            with transaction.atomic():
                # Crear usuario
                nuevo_usuario = TblUsuario.objects.create(
                    usuario_tipodocumento=tipo_documento,
                    usuario_nrodocumento=documento,
                    usuario_nombre=nombre,
                    usuario_paterno=paterno,
                    usuario_materno=materno,
                    usuario_direccion=direccion,
                    usuario_fechanac=nacimiento,
                    usuario_sexo=sexo,
                    usuario_email=correo,
                    usuario_cambiopwd=True,
                    cargo=cargo_nulo,
                    tipo_usuario=tipo_cliente,
                    username=documento,
                    password=make_password(contrasena)
                )

                # Crear cliente vinculado
                TblCliente.objects.create(
                    cliente_tipodocumento=tipo_documento,
                    cliente_nrodocumento=documento,
                    cliente_nombre=nombre,
                    cliente_paterno=paterno,
                    cliente_materno=materno,
                    cliente_fechanac=nacimiento,
                    cliente_telefono=telefono,
                    cliente_email=correo,
                    cliente_sexo=sexo,
                    cliente_direccion=direccion,
                    usuario=nuevo_usuario
                )

                # Enviar correo
                try:
                    send_mail_api(
                        subject='Bienvenido a Nexus Motos',
                        message=f'Hola {nombre}, ya eres parte de nuestros clientes. Tu usuario es: {documento} y tu contraseña: {contrasena}',
                        recipient_list=[correo],
                    )
                except Exception as e_correo:
                    traceback.print_exc()
                    raise ErrorEnvioCorreo(str(e_correo))

            return JsonResponse({'mensaje': f'Se le envió su usuario y contraseña al correo {correo}'})

        except ErrorEnvioCorreo as e:
            mensaje = 'No pudimos enviar el correo con tu contraseña. No se creó tu cuenta; inténtalo nuevamente en unos minutos.'
            if settings.DEBUG:  # en desarrollo mostrar la causa real (p. ej. falta BREVO_API_KEY)
                mensaje += f' [DEBUG: {e}]'
            return JsonResponse({'error': mensaje}, status=500)
        except Exception as e:
            return JsonResponse({'error': f'Ocurrió un error: {str(e)}'}, status=500)

    return render(request, 'catalogo/registro_cliente.html')

@login_required
def cambiar_contrasena(request):
    if request.method == 'POST':
        nueva = request.POST.get('nueva')
        confirmar = request.POST.get('confirmar')

        if nueva != confirmar:
            return JsonResponse({'error': 'Las contraseñas no coinciden'}, status=400)

        user = request.user
        user.password = make_password(nueva)
        user.usuario_cambiopwd = False
        user.save()

        # Mantener sesión activa tras cambiar password
        update_session_auth_hash(request, user)
        
        tipo_usuario = user.tipo_usuario.tipo_usuario_descrip.lower()
        return JsonResponse({
            'mensaje': 'Contraseña modificada correctamente',
            'redirect_url': reverse('inicio' if tipo_usuario == 'cliente' else 'home')
        })

    return render(request, 'catalogo/cambiar_contrasena.html')

def catalogo_productos(request):
    try:
        productos = TblProducto.objects.filter(prod_estado=True)
        return render(request, 'catalogo/catalogo_productos.html', {'productos': productos})
    except Exception as e:
        print("ERROR:", str(e))
        return HttpResponse("Ocurrió un error: " + str(e))

def detalle_catalogo(request, prod_id):
    try:
        producto = get_object_or_404(TblProducto, prod_id=prod_id, prod_estado=True)
        return render(request, 'catalogo/detalle_catalogo.html', {'producto': producto})
    except Exception as e:
        return HttpResponse(f"Error al cargar producto: {e}")

#### CATALOGO MOTOS ####
def _filtro_categorias(categorias):
    """Productos que tienen ALGUNA de las categorías. prod_categoria guarda varias separadas por ", "
    ("Deportiva, Pistera"), así que se busca la palabra completa: 'Deportiva' no debe coincidir con 'Semideportiva'.
    Sin distinguir mayúsculas (la lista guarda DEPORTIVA y los datos anteriores Deportiva): __iregex, porque en MySQL
    __regex usa REGEXP BINARY."""
    filtro = Q()
    for categoria in categorias:
        filtro |= Q(prod_categoria__iregex=r'(^|, )' + re.escape(categoria) + r'(,|$)')
    return filtro


def _productos_en_stock(grupo):
    """Productos activos del grupo con stock en almacén: kardex > 0 y, si tienen variantes activas,
    al menos una con stock (las inactivas no se pueden comprar). Es lo que alimenta las opciones de los filtros."""
    productos = list(TblProducto.objects.filter(prod_grupo=grupo, prod_estado=True, tblkardex__kardex_stock_actual__gt=0))
    stock_variantes = {}
    for prod_id, stock_var in (TblProductoVariante.objects.filter(prod__in=productos, prod_var_estado=True)
                               .values_list('prod_id', 'prod_var_stock')):
        stock_variantes[prod_id] = stock_variantes.get(prod_id, 0) + int(stock_var or 0)
    return [p for p in productos if stock_variantes.get(p.prod_id, 1) > 0]

def _colores_en_stock(productos):
    """Colores de las variantes activas con stock de esos productos (opciones del filtro "Color")."""
    return sorted(TblProductoVariante.objects
                  .filter(prod__in=productos, prod_var_estado=True, prod_var_stock__gt=0)
                  .exclude(prod_var_color='').values_list('prod_var_color', flat=True).distinct())

def _filtro_colores(colores):
    """Productos con alguna variante activa con stock en alguno de esos colores."""
    return Q(prod_id__in=TblProductoVariante.objects
             .filter(prod_var_color__in=colores, prod_var_estado=True, prod_var_stock__gt=0)
             .values('prod_id'))

@logout_no_cliente
def catalogo_motos(request):
    # Solo se ofrecen marcas, categorías, cilindradas y colores de las motos que hoy hay en almacén
    motos = _productos_en_stock('MOTOCICLETA')
    marcas_en_stock = {p.prod_marca for p in motos}
    categorias_en_stock = set()
    for p in motos:
        categorias_en_stock.update(c.strip().upper() for c in (p.prod_categoria or '').split(',') if c.strip())
    return render(request, 'catalogo/catalogo_motos.html', {
        'marcas': [m for m in TblOpcion.marcas_por_tipo().get(TblOpcion.TIPO_MOTOCICLETA, []) if m in marcas_en_stock],
        'categorias': [c for c in TblOpcion.nombres(TblOpcion.CATEGORIA) if c.upper() in categorias_en_stock],
        'cilindradas': sorted({p.prod_cilindrada for p in motos if p.prod_cilindrada},
                              key=lambda c: (int(re.sub(r'\D', '', c) or 0), c)),
        'colores': _colores_en_stock(motos),
    })

def busqueda_motos(request):
    filtros = Q()
    
    marcas = request.GET.getlist('marca')
    categorias = request.GET.getlist('categoria')
    cilindradas = request.GET.getlist('cilindrada')
    colores = request.GET.getlist('color')
    precio_max = request.GET.get('precio_max')
    solo_disponibles = request.GET.get('disponibles') == '1'

    if marcas:
        filtros &= Q(prod_marca__in=marcas)
    if categorias:
        filtros &= _filtro_categorias(categorias)
    if cilindradas:
        filtros &= Q(prod_cilindrada__in=cilindradas)
    if colores:
        filtros &= _filtro_colores(colores)

    try:
        productos = TblProducto.objects.filter(filtros, prod_grupo='MOTOCICLETA', prod_estado=True).select_related('tblkardex')
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error:")
        print(str(e))

    # El slider filtra por PRECIO DE VENTA (con margen), no por costo
    techo = float(precio_max) if precio_max else None

    data = []
    for p in productos:
        kardex = getattr(p, 'tblkardex', None)
        if kardex is None:
            continue  # sin kardex no hay precio ni stock
        precio = kardex.precio_venta
        if techo is not None and precio > techo:
            continue
        stock = max(0, int(kardex.kardex_stock_actual or 0))   # el mismo stock del almacén
        if solo_disponibles and stock <= 0:
            continue
        data.append({
            'id': p.prod_id,
            'nombre': p.prod_nombre,
            'modelo': p.prod_modelo,
            'motor': p.prod_motor,
            'marca': p.prod_marca,
            'categoria': p.prod_categoria,
            'precio': precio,
            'stock': stock,
            'imagen': p.url_miniatura,
        })
    
    return JsonResponse({'productos': data})

def detalle_moto(request, prod_id):
    producto = TblProducto.objects.get(prod_id=prod_id)
    try:
        kardex = TblKardex.objects.get(prod=producto)
        precio = kardex.precio_venta
        stock_actual = max(0, int(kardex.kardex_stock_actual or 0))
    except TblKardex.DoesNotExist:
        kardex = None
        precio = None
        stock_actual = 0

    categorias = [c.strip() for c in (producto.prod_categoria or '').split(',') if c.strip()]
    relacionados = TblProducto.objects.filter(
        _filtro_categorias(categorias) if categorias else Q(pk__in=[]),
        tblkardex__isnull=False
    ).exclude(prod_id=prod_id).select_related('tblkardex')[:5]

    # Colores de la moto: los de sus variantes activas con stock (no se elige color al comprar: la moto se cotiza)
    colores = [c.title() for c in TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True, prod_var_stock__gt=0)
               .exclude(prod_var_color='').order_by('prod_var_color').values_list('prod_var_color', flat=True).distinct()]

    # Ficha técnica: solo los datos que tiene la moto
    ficha = [(etiqueta, valor) for etiqueta, valor in [
        ('Marca', producto.prod_marca),
        ('Modelo', producto.prod_modelo),
        ('Categoría', ', '.join(c.title() for c in categorias)),
        ('Motor', producto.prod_motor),
        ('Cilindrada', producto.prod_cilindrada),
        ('Potencia', producto.prod_potencia),
        ('Año de fabricación', producto.prod_aniofabricacion),
        ('Freno delantero', producto.prod_freno_delantero),
        ('Freno posterior', producto.prod_freno_posterior),
        ('Neumático delantero', producto.prod_neumatico_delantero),
        ('Neumático posterior', producto.prod_neumatico_posterior),
        ('Suspensión delantera', producto.prod_suspension_delantera),
        ('Suspensión posterior', producto.prod_suspension_posterior),
        ('Rendimiento por galón', producto.prod_rendimiento_galon),
        ('Colores', ', '.join(colores)),
        ('Código', producto.prod_codigo_interno),
    ] if valor]

    return render(request, "catalogo/detalle_moto.html", {
        "producto": producto,
        "precio": precio,
        "stock_actual": stock_actual,
        "categorias": [c.title() for c in categorias],
        "colores": colores,
        "ficha": ficha,
        "galeria": list(TblProductoImagen.galeria(prod_id)),
        "relacionados": relacionados,
    })

def cotizar_moto(request, prod_id):
    try:
        producto = TblProducto.objects.get(prod_id=prod_id)
    except TblProducto.DoesNotExist:
        #return render(request, "404.html", status=404)
        print("Error: Producto no existe")

    return render(request, "catalogo/cotizar_moto.html", {
        "producto": producto,
    })

def fetch_resources(uri, rel):
    """
    Convierte rutas relativas a rutas absolutas para que xhtml2pdf pueda acceder a archivos estáticos (como imágenes).
    """
    if uri.startswith(settings.STATIC_URL):
        path = os.path.join(settings.STATIC_ROOT, uri.replace(settings.STATIC_URL, ""))
        return path
    return uri

def enviar_cotizacion(request):
    if request.method == 'POST':
        nombres = request.POST.get('nombres')
        apellidos = request.POST.get('apellidos')
        documento = request.POST.get('nro_documento')
        tipo_documento = request.POST.get('tipo_documento')
        email = request.POST.get('email')
        telefono = request.POST.get('telefono')
        producto_id = request.POST.get('producto_id')

        try:
            producto = TblProducto.objects.get(prod_id=producto_id)
            kardex = TblKardex.objects.filter(prod=producto).first() #TblKardex.objects.filter(prod=producto).order_by('-kardex_id').first()

            if not kardex:
                return JsonResponse({'error': 'No se encontró el precio del producto.'})
            
            ruta_logo = os.path.join(settings.BASE_DIR, 'staticfiles', 'assets', 'img', 'logos', 'Nexus_2.png')

            context = {
                'nombre_completo': f"{nombres} {apellidos}",
                'documento': documento,
                'tipo_documento': tipo_documento,
                'email': email,
                'telefono': telefono,
                'producto': producto,
                'precio': "{:.2f}".format(kardex.precio_venta),
                'fecha': timezone.localtime().strftime("%d de %B de %Y"),
                'cotizacion_id': "20250717-1201",  # Generar dinámicamente si se desea
                'ruta_logo': ruta_logo.replace('\\', '/'),  # en Windows convierte \ a /
            }

            html = render_to_string("catalogo/cotizacion_pdf.html", context)
            result = BytesIO()
            #pdf = pisa.CreatePDF(html, dest=result)
            pdf = pisa.CreatePDF(html, dest=result, link_callback=fetch_resources)

            if not pdf.err:
                # Preparar archivo adjunto
                pdf_bytes = result.getvalue()
                attachments = [
                    {
                        "name": "cotizacion.pdf",
                        "content": base64.b64encode(pdf_bytes).decode("utf-8"),
                        "contentType": "application/pdf"
                    }
                ]

                # Enviar correo con Brevo API
                send_mail_api(
                    subject="Cotización Nexus Motos",
                    message="Adjunto encontrará su cotización en PDF.",
                    recipient_list=[email],
                    attachments=attachments
                )

                return JsonResponse({'success': True})
            else:
                return JsonResponse({'error': 'Error al generar el PDF.'})

        except TblProducto.DoesNotExist:
            return JsonResponse({'error': 'Producto no encontrado.'})
        except Exception as e:
            return JsonResponse({'error': str(e)})

    return JsonResponse({'error': 'Método no permitido'})

#### CATALOGO ACCESORIOS ####
@logout_no_cliente
def catalogo_accesorios(request):
    # Filtros desde las listas configurables: tipos de accesorio y sus marcas (una marca puede estar en varios tipos)
    # Solo se ofrecen tipos y marcas de los accesorios que hoy hay en almacén
    accesorios = _productos_en_stock('ACCESORIO')
    tipos_en_stock = {p.prod_tipo for p in accesorios}
    tipos = [t for t in TblOpcion.nombres(TblOpcion.TIPO) if t != TblOpcion.TIPO_MOTOCICLETA and t in tipos_en_stock]
    marcas = sorted({p.prod_marca for p in accesorios if p.prod_marca})
    return render(request, 'catalogo/catalogo_accesorios.html', {
        'tipos': tipos, 'marcas': marcas, 'colores': _colores_en_stock(accesorios),
    })

def busqueda_accesorios(request):
    filtros = Q()
    
    categorias = request.GET.getlist('categoria')
    marcas = request.GET.getlist('marca')
    colores_sel = request.GET.getlist('color')
    precio_max = request.GET.get('precio_max')
    solo_disponibles = request.GET.get('disponibles') == '1'

    if colores_sel:
        filtros &= _filtro_colores(colores_sel)
    if categorias:
        filtros &= Q(prod_tipo__in=categorias)
    if marcas:
        filtros &= Q(prod_marca__in=marcas)

    try:
        productos = TblProducto.objects.filter(filtros, prod_grupo='ACCESORIO', prod_estado=True).select_related('tblkardex')
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error:")
        print(str(e))

    # El slider filtra por PRECIO DE VENTA (con margen), no por costo
    techo = float(precio_max) if precio_max else None
    
    # Colores de cada accesorio: los de sus variantes activas (reemplaza al antiguo campo "tono")
    colores = {}
    for prod_id, color in (TblProductoVariante.objects.filter(prod__in=productos, prod_var_estado=True)
                           .exclude(prod_var_color='').values_list('prod_id', 'prod_var_color').distinct().order_by('prod_var_color')):
        colores.setdefault(prod_id, []).append(color)

    # Con variantes, lo vendible es la suma del stock de las variantes activas (las inactivas no se pueden comprar)
    stock_variantes = {}
    for prod_id, stock_var in TblProductoVariante.objects.filter(prod__in=productos, prod_var_estado=True).values_list('prod_id', 'prod_var_stock'):
        stock_variantes[prod_id] = stock_variantes.get(prod_id, 0) + int(stock_var or 0)

    data = []
    for p in productos:
        kardex = getattr(p, 'tblkardex', None)
        if kardex is None:
            continue  # sin kardex no hay precio ni stock
        precio = kardex.precio_venta
        if techo is not None and precio > techo:
            continue
        stock = max(0, stock_variantes[p.prod_id] if p.prod_id in stock_variantes else int(kardex.kardex_stock_actual or 0))
        if solo_disponibles and stock <= 0:
            continue
        data.append({
            'stock': stock,
            'id': p.prod_id,
            'nombre': p.prod_nombre,
            'modelo': p.prod_modelo,
            'colores': colores.get(p.prod_id, []),
            'marca': p.prod_marca,
            'categoria': p.prod_categoria,
            'precio': precio,
            'imagen': p.url_miniatura,
        })
    
    return JsonResponse({'productos': data})

def detalle_accesorio(request, prod_id):
    producto = TblProducto.objects.get(prod_id=prod_id)

    try:
        kardex = TblKardex.objects.get(prod=producto)
        stock_actual = int(kardex.kardex_stock_actual or 0)
        precio = kardex.precio_venta
    except TblKardex.DoesNotExist:
        stock_actual = 0
        precio = None

    # Variantes activas (color / talla) con su stock disponible = stock de la variante menos lo que ya hay en el carrito
    carrito = request.session.get('carrito', {})
    variantes_activas = list(TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True))

    por_variante = {}   # variante_id -> unidades en el carrito
    sin_variante = 0    # unidades en el carrito de un producto sin variantes
    for item in carrito.values():
        if int(item.get('prod_id') or 0) != int(prod_id):
            continue
        cantidad_item = int(item.get('cantidad', 0))
        variante_item = item.get('variante_id')
        if not variante_item and item.get('talla'):
            # Ítem de antes de las variantes: solo traía la talla
            coincide = next((v for v in variantes_activas if v.prod_var_color == '' and v.prod_var_talla == item['talla']), None)
            variante_item = coincide.pk if coincide else None
        if variante_item:
            por_variante[variante_item] = por_variante.get(variante_item, 0) + cantidad_item
        else:
            sin_variante += cantidad_item

    variantes = []
    for v in sorted(variantes_activas, key=lambda x: (x.prod_var_color, orden_talla(x.prod_var_talla))):
        en_carrito_variante = por_variante.get(v.pk, 0)
        variantes.append({
            'id': v.pk, 'color': v.prod_var_color, 'talla': v.prod_var_talla,
            'stock': v.prod_var_stock, 'en_carrito': en_carrito_variante,
            'disponible': max(0, v.prod_var_stock - en_carrito_variante),
        })
    colores = sorted({v['color'] for v in variantes if v['color']})
    tallas = sorted({v['talla'] for v in variantes if v['talla']}, key=orden_talla)

    en_carrito = sin_variante
    stock_disponible = None if variantes else max(0, stock_actual - en_carrito)

    # Ficha técnica del accesorio: solo los datos que tiene (colores y tallas salen de sus variantes activas)
    ficha = [(etiqueta, valor) for etiqueta, valor in [
        ('Tipo', producto.prod_tipo),
        ('Marca', producto.prod_marca),
        ('Modelo', producto.prod_modelo),
        ('Material', producto.prod_material),
        ('Certificación', producto.prod_certificacion),
        ('Colores', ', '.join(c.title() for c in colores)),
        ('Tallas', ', '.join(tallas)),
        ('Código', producto.prod_codigo_interno),
    ] if valor]

    relacionados = TblProducto.objects.filter(
        prod_tipo=producto.prod_tipo,
        tblkardex__isnull=False
    ).exclude(prod_id=prod_id).select_related('tblkardex')[:5]

    return render(request, "catalogo/detalle_accesorio.html", {
        "producto": producto,
        "precio": precio,
        "stock_actual": stock_actual,
        "galeria": list(TblProductoImagen.galeria(prod_id)),
        "ficha": ficha,
        "stock_disponible": stock_disponible,     # solo sin variantes
        "en_carrito": en_carrito,                 # solo sin variantes
        "variantes": variantes,                   # con variantes: cada una trae su stock disponible y lo que hay en el carrito
        "colores": colores,
        "tallas": tallas,
        "relacionados": relacionados,
    })

@require_POST
def agregar_a_carrito(request):
    data = json.loads(request.body)

    prod_id = int(data['prod_id'])
    prod_marca = data.get('prod_marca', '')
    # El JS nuevo envía "prod_tipo"; se acepta también "prod_codigo" por si el navegador conserva el JS anterior en caché
    prod_tipo = data.get('prod_tipo') or data.get('prod_codigo', '')
    prod_modelo = data.get('prod_modelo', '')
    variante_id = data.get('variante_id')      # variante elegida (color / talla)
    talla = (data.get('talla') or '').strip()  # el JS anterior a las variantes enviaba solo la talla
    cantidad = int(data.get('cantidad', 1) or 1)

    # 1) Obtener producto y precio/stock desde BD
    producto = get_object_or_404(TblProducto, prod_id=prod_id)

    # Variante elegida: si el producto tiene variantes activas, debe venir una válida
    variantes_activas = TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)
    variante = None
    if variantes_activas.exists():
        if variante_id:
            variante = variantes_activas.filter(pk=variante_id).first()
        elif talla:
            variante = variantes_activas.filter(prod_var_color='', prod_var_talla=talla).first()
        if variante is None:
            return JsonResponse({'success': False, 'mensaje': 'Elige el color y la talla antes de agregar el producto.'})
    elif variante_id or talla:
        return JsonResponse({'success': False, 'mensaje': 'Este producto no maneja variantes.'})

    precio = 0.0
    stock_db = 0

    try:
        kardex = TblKardex.objects.get(prod=producto)
        precio = kardex.precio_venta
        stock_db = int(kardex.kardex_stock_actual or 0)
    except TblKardex.DoesNotExist:
        # Si no hay kardex, queda stock_db = 0
        pass

    # Con variante, el stock real es el de esa variante
    if variante is not None:
        stock_db = int(variante.prod_var_stock or 0)

    # 2) Leer carrito de SESSION
    carrito = request.session.get('carrito', {})

    # clave de item - estructura: "prodId_v<idVariante>" o "prodId" (los ítems antiguos usaban "prodId_talla")
    key = f"{prod_id}_v{variante.pk}" if variante is not None else str(prod_id)

    cantidad_en_carrito = 0
    if key in carrito:
        cantidad_en_carrito = int(carrito[key].get('cantidad', 0))

    disponible = max(0, stock_db - cantidad_en_carrito)
    if cantidad > disponible:
        # No permitir pasarse del stock disponible real
        return JsonResponse({
            'success': False,
            'mensaje': f'Stock insuficiente. {disponible} disponibles.'
        })

    # 3) Agregar/actualizar item en carrito
    if key in carrito:
        carrito[key]['cantidad'] = cantidad_en_carrito + cantidad
        carrito[key]['stock'] = stock_db         # guardamos referencia de stock actual
        carrito[key]['precio'] = precio          # mantenemos precio vigente
    else:
        carrito[key] = {
            'prod_id': prod_id,                  # útil para la vista detalle
            'marca': prod_marca,
            'codigo': prod_tipo,
            'modelo': prod_modelo,
            'precio': precio,
            'imagen': producto.url_miniatura,    # la foto sale del producto, no de lo que mande el navegador
            'stock': stock_db,
            'cantidad': cantidad,
            'variante_id': variante.pk if variante is not None else None,
            'color': variante.prod_var_color if variante is not None else '',
            'talla': variante.prod_var_talla if variante is not None else ''
        }

    request.session['carrito'] = carrito
    request.session.modified = True

    total_items = sum(int(item['cantidad']) for item in carrito.values())
    request.session['carrito_total'] = total_items

    return JsonResponse({
        'success': True,
        'producto': carrito[key],
        'total_items': total_items
    })

def _stock_actual_item(item):
    """
    Devuelve el stock actual desde BD para el item del carrito.
    Con variante (color/talla) -> stock de esa variante. Si no, stock del kardex.
    """
    prod_id = int(item.get('prod_id', 0) or 0)
    talla = (item.get('talla') or '').strip()

    try:
        producto = TblProducto.objects.get(prod_id=prod_id)
    except TblProducto.DoesNotExist:
        return 0

    variante_id = item.get('variante_id')
    if variante_id:
        variante = TblProductoVariante.objects.filter(pk=variante_id, prod=producto).first()
        return int(variante.prod_var_stock or 0) if variante is not None and variante.prod_var_estado else 0

    if talla:  # ítem de antes de las variantes: solo traía la talla
        talla_obj = TblProductoVariante.objects.filter(
            prod=producto, prod_var_color='', prod_var_talla=talla
        ).first()
        return int(talla_obj.prod_var_stock or 0) if talla_obj else 0

    kardex = TblKardex.objects.filter(prod=producto).first()
    return int(kardex.kardex_stock_actual or 0) if kardex else 0


def _estado_item(cantidad, stock):
    """
    Retorna uno de: 'agotado', 'excede', 'igual', 'ok'
    Según las casuísticas.
    """
    if stock <= 0:
        return 'agotado'
    if cantidad > stock:
        return 'excede'
    if cantidad == stock:
        return 'igual'
    return 'ok'


def _recalcular_resumen_y_bloqueo(carrito):
    """
    Recalcula total, cantidad_total, total_items (para el badge),
    y si el checkout debe bloquearse (algún item excede o está agotado).
    """
    total = 0.0
    cantidad_total = 0
    bloqueo_checkout = False

    for it in carrito.values():
        cant = int(it.get('cantidad', 0) or 0)
        precio = float(it.get('precio', 0) or 0)
        total += cant * precio
        cantidad_total += cant

        stock_db = _stock_actual_item(it)
        estado = _estado_item(cant, stock_db)
        if estado in ('agotado', 'excede'):
            bloqueo_checkout = True

    total_items = cantidad_total
    return total, cantidad_total, total_items, bloqueo_checkout


def _refrescar_precios_carrito(carrito):
    """Vuelve a leer el precio de venta vigente desde el kardex.

    Evita que el cliente pague un precio viejo (p.ej. el costo, de antes del
    cambio a margen). Devuelve True si actualizó algún precio.
    """
    if not carrito:
        return False

    prod_ids = {int(item['prod_id']) for item in carrito.values() if item.get('prod_id')}
    if not prod_ids:
        return False

    # prod_id -> (costo, margen). Antes se pasaban tuplas de 3 valores a dict() y fallaba con cualquier ítem en el carrito.
    precios = {
        prod_id: (costo, margen)
        for prod_id, costo, margen in TblKardex.objects.filter(prod_id__in=prod_ids).values_list(
            'prod_id', 'kardex_precio_vigente', 'kardex_porcentaje_utilidad'
        )
    }

    cambio = False
    for item in carrito.values():
        prod_id = item.get('prod_id')
        if not prod_id:
            continue
        datos = precios.get(int(prod_id))
        if not datos:
            continue
        costo, margen = float(datos[0] or 0), float(datos[1] or 0)
        # Mismo cálculo que TblKardex.precio_venta (costo neto sin IGV -> precio con IGV)
        precio_nuevo = 0.0 if margen >= 100 else round(costo / (1 - margen / 100) * 1.18, 2)
        if abs(float(item.get('precio', 0) or 0) - precio_nuevo) > 0.004:
            item['precio'] = precio_nuevo
            cambio = True

    return cambio


def vista_carrito(request):
    carrito = request.session.get('carrito', {})

    if _refrescar_precios_carrito(carrito):
        request.session['carrito'] = carrito
        request.session.modified = True

    productos = []
    bloqueo_checkout = False
    total = 0.0
    cantidad_total = 0

    for key, item in carrito.items():
        stock_db = _stock_actual_item(item)
        cantidad = int(item.get('cantidad', 0) or 0)
        precio = float(item.get('precio', 0) or 0)
        subtotal = cantidad * precio
        estado = _estado_item(cantidad, stock_db)

        if estado in ('agotado', 'excede'):
            bloqueo_checkout = True

        productos.append({
            'key': key,
            'prod_id': item.get('prod_id'),
            'codigo': item.get('codigo'),
            'marca': item.get('marca'),
            'modelo': item.get('modelo'),
            'color': item.get('color') or None,
            'talla': item.get('talla') or None,
            'precio': precio,
            'cantidad': cantidad,
            # Siempre desde el id del producto: los carritos guardados antes traían solo el nombre del archivo
            'imagen': reverse('imagen_producto', args=[item.get('prod_id')]) + '?m=1',
            'stock': stock_db,
            'estado': estado,
            'subtotal': subtotal,
        })

        total += subtotal
        cantidad_total += cantidad

    return render(request, 'catalogo/carrito.html', {
        'productos': productos,
        'total': total,
        'cantidad_total': cantidad_total,
        'bloqueo_checkout': bloqueo_checkout,
        'MP_PUBLIC_KEY': settings.MP_PUBLIC_KEY,
    })


@require_POST
def cambiar_cantidad_carrito(request):
    """
    Cambia la cantidad de un ítem: delta = +1 o -1.
    Aplica límites: mínimo 1, máximo stock actual.
    Actualiza sesión, devuelve UI state, totales y bloqueo checkout.
    """
    try:
        data = json.loads(request.body)
        key = data.get('key')
        delta = int(data.get('delta', 0) or 0)

        carrito = request.session.get('carrito', {})
        if key not in carrito:
            return JsonResponse({'success': False, 'mensaje': 'Producto no encontrado en el carrito'})

        item = carrito[key]
        stock_db = _stock_actual_item(item)
        cantidad_actual = int(item.get('cantidad', 0) or 0)

        # Caso stock 0: no se puede sumar ni restar (quedan deshabilitados)
        if stock_db <= 0:
            estado = 'agotado'
            # no cambiamos cantidad; invitamos a eliminar
            total, cantidad_total, total_items, bloqueo = _recalcular_resumen_y_bloqueo(carrito)
            return JsonResponse({
                'success': True,
                'item': {
                    'key': key,
                    'cantidad': cantidad_actual,
                    'stock': stock_db,
                    'estado': estado,
                    'subtotal': cantidad_actual * float(item.get('precio', 0) or 0)
                },
                'resumen': {
                    'total': total,
                    'cantidad_total': cantidad_total,
                    'bloqueo_checkout': bloqueo
                },
                'total_items': total_items
            })

        # Aplicar delta con límites
        nueva_cantidad = cantidad_actual + delta
        if nueva_cantidad < 1:
            nueva_cantidad = 1
        if nueva_cantidad > stock_db:
            nueva_cantidad = stock_db

        item['cantidad'] = nueva_cantidad
        carrito[key] = item
        request.session['carrito'] = carrito
        request.session.modified = True

        # Recalcular resumen y bloqueo
        total, cantidad_total, total_items, bloqueo = _recalcular_resumen_y_bloqueo(carrito)

        # También guardamos el total de items para el badge global
        request.session['carrito_total'] = total_items

        estado = _estado_item(nueva_cantidad, stock_db)

        return JsonResponse({
            'success': True,
            'item': {
                'key': key,
                'cantidad': nueva_cantidad,
                'stock': stock_db,
                'estado': estado,
                'subtotal': nueva_cantidad * float(item.get('precio', 0) or 0)
            },
            'resumen': {
                'total': total,
                'cantidad_total': cantidad_total,
                'bloqueo_checkout': bloqueo
            },
            'total_items': total_items
        })
    except Exception as e:
        return JsonResponse({'success': False, 'mensaje': str(e)})


@require_POST
def eliminar_producto_carrito(request):
    try:
        data = json.loads(request.body)
        key = data.get('key')

        carrito = request.session.get('carrito', {})

        if key in carrito:
            del carrito[key]
            request.session['carrito'] = carrito
            request.session.modified = True

            total, cantidad_total, total_items, bloqueo = _recalcular_resumen_y_bloqueo(carrito)

            # También guardamos el total de items para el badge global
            request.session['carrito_total'] = total_items

            return JsonResponse({
                'success': True,
                'total_items': total_items,
                'resumen': {
                    'total': total,
                    'cantidad_total': cantidad_total,
                    'bloqueo_checkout': bloqueo
                }
            })
        else:
            return JsonResponse({'success': False, 'mensaje': 'Producto no encontrado en el carrito'})
    except Exception as e:
        return JsonResponse({'success': False, 'mensaje': str(e)})

def _json_body(request: HttpRequest):
    try:
        return json.loads(request.body.decode('utf-8'))
    except:
        return {}

def _bad(msg, code=400):
    return JsonResponse({'success': False, 'message': msg}, status=code)

def _ok(data=None):
    payload = {'success': True}
    if data is not None:
        payload.update(data)
    return JsonResponse(payload)

# ---------- FACTURA EN SESIÓN ----------
def factura_set(request: HttpRequest):
    if request.method != 'POST':
        return _bad('Método no permitido', 405)
    data = _json_body(request)
    ruc = (data.get('ruc') or '').strip()

    if not (ruc.isdigit() and len(ruc) == 11):
        return _bad('RUC inválido')

    # Razón social y dirección salen siempre de Factiliza, no de lo que mande el navegador (datos fiscales de la factura)
    datos = _factiliza_ruc(ruc)
    if datos is None:
        return _bad('No encontramos ese RUC. Verifica el número o continúa con boleta.')

    request.session['factura_tmp'] = {
        'ruc': datos['ruc'],
        'razon_social': datos['razon_social'],
        'direccion': datos['direccion'],
    }
    request.session.modified = True
    return _ok()

def factura_clear(request: HttpRequest):
    if request.method != 'POST':
        return _bad('Método no permitido', 405)
    request.session.pop('factura_tmp', None)
    request.session.modified = True
    return _ok()

# ---------- CUENTA DEL CLIENTE: para comprar hay que iniciar sesión (o crear la cuenta antes) ----------
def _documento_registrado(tipo, doc):
    """El documento ya es de un cliente o de un usuario (incluye al personal: `username` es el documento y es único)."""
    return (TblCliente.objects.filter(cliente_tipodocumento=tipo, cliente_nrodocumento=doc).exists()
            or TblUsuario.objects.filter(Q(username=doc) | Q(usuario_nrodocumento=doc)).exists())


def _correo_registrado(correo):
    """El correo (sin distinguir mayúsculas) ya está en un cliente o en un usuario: repetido rompería `recuperar_cuenta`."""
    return (TblCliente.objects.filter(cliente_email__iexact=correo).exists()
            or TblUsuario.objects.filter(Q(usuario_email__iexact=correo) | Q(email__iexact=correo)).exists())


def _telefono_registrado(telefono):
    return TblCliente.objects.filter(cliente_telefono=telefono).exists()   # tbl_usuario no guarda teléfono


def _duplicados_cliente(tipo, doc, correo, telefono):
    """Mensaje del primer dato que ya pertenece a otra cuenta, o None si el cliente es nuevo."""
    if _documento_registrado(tipo, doc):
        return 'Este documento ya está registrado. Inicia sesión con tu cuenta.'
    if correo and _correo_registrado(correo):
        return 'Este correo ya está registrado con otra cuenta.'
    if telefono and _telefono_registrado(telefono):
        return 'Este teléfono ya está registrado con otra cuenta.'
    return None


def _cliente_actual(request):
    """El cliente de la sesión iniciada (None si no hay sesión o es una cuenta del personal). La compra se hace siempre a nombre
    de este cliente; no se confía en ningún id guardado antes en la sesión."""
    if not request.user.is_authenticated:
        return None
    return TblCliente.objects.filter(usuario=request.user).first()


def _abrir_sesion_cliente(request, user, cliente):
    """Inicia la sesión del cliente igual que `login_view` (id de usuario y cliente en la sesión)."""
    login(request, user)
    request.session['id'] = user.id
    request.session['cliente_id'] = cliente.cliente_id


def _errores_password(password, usuario):
    """Mensajes en español si la contraseña no pasa los validadores de Django (largo, común, solo números, parecida a los datos)."""
    textos = {
        'password_too_short': 'La contraseña debe tener al menos 8 caracteres.',
        'password_too_common': 'Esa contraseña es muy común; elige otra.',
        'password_entirely_numeric': 'La contraseña no puede ser solo números.',
        'password_too_similar': 'La contraseña se parece demasiado a tus datos.',
    }
    try:
        validate_password(password, user=usuario)
    except ValidationError as e:
        return ' '.join(textos.get(err.code, 'La contraseña no es válida.') for err in e.error_list)
    return None


def cliente_validar(request):
    """Avisa mientras el visitante escribe si su documento, correo o teléfono ya pertenecen a una cuenta (formulario "Soy nuevo").
    Público y con límite por IP: revela si un dato está registrado."""
    if _consultas_excedidas(request, 'cliente_validar', 60):
        return JsonResponse({'error': 'Demasiadas consultas. Inténtalo más tarde.'}, status=429)
    tipo = (request.GET.get('tipo') or 'DNI').strip()
    doc = (request.GET.get('documento') or '').strip()
    correo = (request.GET.get('correo') or '').strip()
    telefono = (request.GET.get('telefono') or '').strip()
    respuesta = {}
    if doc:
        respuesta['documento'] = _documento_registrado(tipo, doc)
    if correo:
        respuesta['correo'] = _correo_registrado(correo)
    if telefono:
        respuesta['telefono'] = _telefono_registrado(telefono)
    return JsonResponse(respuesta)


@require_POST
def cuenta_ingresar(request):
    """Inicia sesión desde el carrito (documento + contraseña). Solo cuentas de cliente activas."""
    if _consultas_excedidas(request, 'cuenta_ingresar', 15):   # por hora y por IP
        return _bad('Demasiados intentos. Inténtalo más tarde.', 429)
    data = _json_body(request)
    doc = (data.get('documento') or '').strip()
    password = data.get('password') or ''
    if not doc or not password:
        return _bad('Ingresa tu documento y tu contraseña.')

    user = authenticate(request, username=doc, password=password)
    if user is None:
        registrado = TblUsuario.objects.filter(username=doc).first()
        # authenticate() rechaza a los inactivos: se avisa solo si la contraseña es correcta
        if registrado and not registrado.is_active and registrado.check_password(password):
            return _bad('Tu cuenta está inactiva. Contacta al administrador.', 403)
        return _bad('Documento o contraseña incorrectos.', 401)
    if user.tipo_usuario.tipo_usuario_descrip.lower() != 'cliente':
        return _bad('Esa cuenta es del personal. Para comprar usa una cuenta de cliente.', 403)
    cliente = TblCliente.objects.filter(usuario=user).first()
    if cliente is None:
        return _bad('No encontramos tu ficha de cliente. Contacta al administrador.', 403)

    _abrir_sesion_cliente(request, user, cliente)
    # Las cuentas creadas antes como invitado entran con una contraseña temporal que debe cambiarse
    return _ok({'cambiar_pwd': bool(user.usuario_cambiopwd), 'url_cambiar': reverse('cambiar_contrasena')})


@require_POST
def cuenta_registrar(request):
    """Crea la cuenta de un cliente nuevo desde el carrito (con la contraseña que él elige) y deja la sesión iniciada."""
    if _consultas_excedidas(request, 'cuenta_registrar', 20):   # por hora y por IP
        return _bad('Demasiados intentos. Inténtalo más tarde.', 429)
    data = _json_body(request)

    tipo = (data.get('tipo_documento') or '').strip()
    doc = (data.get('documento') or '').strip()
    nombre = (data.get('nombre') or '').strip()
    paterno = (data.get('paterno') or '').strip()
    materno = (data.get('materno') or '').strip()
    correo = (data.get('correo') or '').strip()
    telefono = (data.get('telefono') or '').strip()
    direccion = (data.get('direccion') or '').strip()
    nacimiento = (data.get('nacimiento') or '').strip()
    sexo = (data.get('sexo') or '').strip()
    password = data.get('password') or ''
    password2 = data.get('password2') or ''

    if tipo not in ('DNI', 'CE'):
        return _bad('Tipo de documento inválido')
    if not doc.isdigit() or (tipo == 'DNI' and len(doc) != 8) or (tipo == 'CE' and len(doc) != 12):
        return _bad('Número de documento inválido')
    try:
        validate_email(correo)
    except ValidationError:
        return _bad('Correo inválido')
    if not telefono.isdigit():
        return _bad('Ingresa un teléfono válido (solo números).')
    for campo, val in [('nombre', nombre), ('paterno', paterno), ('materno', materno), ('dirección', direccion), ('sexo', sexo)]:
        if not val:
            return _bad(f'El campo {campo} es obligatorio')
    # La fecha de nacimiento no puede ser futura ni de hace más de 110 años
    try:
        fecha_nac = datetime.date.fromisoformat(nacimiento)
    except ValueError:
        return _bad('Ingresa una fecha de nacimiento válida.')
    hoy = timezone.localdate()
    if fecha_nac > hoy or fecha_nac < hoy.replace(year=hoy.year - 110, day=min(hoy.day, 28)):
        return _bad('Ingresa una fecha de nacimiento válida.')

    duplicado = _duplicados_cliente(tipo, doc, correo, telefono)
    if duplicado:
        return _bad(duplicado, 409)

    if password != password2:
        return _bad('Las contraseñas no coinciden.')
    error_password = _errores_password(password, TblUsuario(username=doc, first_name=nombre, last_name=paterno, email=correo))
    if error_password:
        return _bad(error_password)

    try:
        tipo_cliente = TblTipoUsuario.objects.get(tipo_usuario_descrip__iexact='cliente')
        cargo_nulo = TblCargo.objects.get(cargo_emp_descrip__iexact='Sin_cargo')
    except Exception:
        return _bad('No se pudo obtener tipo de usuario/cargo', 500)

    with transaction.atomic():
        nuevo_usuario = TblUsuario.objects.create(
            usuario_tipodocumento=tipo,
            usuario_nrodocumento=doc,
            usuario_nombre=nombre,
            usuario_paterno=paterno,
            usuario_materno=materno,
            usuario_direccion=direccion,
            usuario_fechanac=fecha_nac,
            usuario_sexo=sexo,
            usuario_email=correo,
            usuario_cambiopwd=False,   # la contraseña la eligió él
            cargo=cargo_nulo,
            tipo_usuario=tipo_cliente,
            username=doc,
            password=make_password(password)
        )
        nuevo_cliente = TblCliente.objects.create(
            cliente_tipodocumento=tipo,
            cliente_nrodocumento=doc,
            cliente_nombre=nombre,
            cliente_paterno=paterno,
            cliente_materno=materno,
            cliente_fechanac=fecha_nac,
            cliente_telefono=telefono,
            cliente_email=correo,
            cliente_sexo=sexo,
            cliente_direccion=direccion,
            usuario=nuevo_usuario
        )

    user = authenticate(request, username=doc, password=password)
    if user is None:
        return _bad('Tu cuenta se creó, pero no pudimos iniciar la sesión. Ingresa con tu documento y contraseña.', 500)
    _abrir_sesion_cliente(request, user, nuevo_cliente)
    return _ok()

def numero_a_letras(numero):
    parte_entera = int(numero)
    parte_decimal = int(round((numero - parte_entera) * 100))

    texto = num2words(parte_entera, lang='es').upper()
    return f"{texto} Y {parte_decimal:02d}/100 NUEVOS SOLES"


@transaction.atomic
def registrar_venta(request, pago=None):
    """Registra la venta online. `pago` (dict de verificar_pago_mp) trae el id del pago y la comisión real
    de Mercado Pago, que se guardan en la venta (venta_pago_id es único: un pago = una venta)."""
    carrito = request.session.get('carrito', [])

    # Última barrera: el precio se cobra siempre el vigente del kardex
    if _refrescar_precios_carrito(carrito):
        request.session['carrito'] = carrito
        request.session.modified = True

    factura_tmp = request.session.get('factura_tmp')

    if not carrito:
        raise ValueError("El carrito está vacío, no se puede registrar la venta")

    # La venta es siempre del cliente con sesión iniciada (no de un id guardado antes en la sesión)
    cliente = _cliente_actual(request)
    if cliente is None:
        raise ValueError("Inicia sesión con tu cuenta de cliente para registrar la compra")
    cliente_id = cliente.cliente_id

    # calcular totales
    subtotal = sum(float(item['precio']) * item['cantidad'] for item in carrito.values()) # incluye IGV
    igv = 18
    venta_subtotal = round(subtotal / (1 + (igv / 100)), 2)
    venta_igv = round(venta_subtotal * (igv / 100), 2)
    venta_total = subtotal

    fch_act = timezone.now()

    # tipo de comprobante
    tipo_comprobante = 'Factura' if factura_tmp else 'Boleta'
    try:
        tipo_doc_obj = TblTipoDocAlmacen.objects.get(tipo_doc_almacen_descripcion=tipo_comprobante)
    except TblTipoDocAlmacen.DoesNotExist:
        raise ValueError("Tipo de comprobante no existe")

    if tipo_comprobante == 'Boleta':
        tipo_cod_prefijo = 'B001'
    else:
        tipo_cod_prefijo = 'F001'

    # Obtener las ventas que tienen ese tipo_comprobante
    ventas = TblVenta.objects.filter(
        venta_tipo_comprobante=tipo_comprobante
    )

    # Extraer el correlativo mayor
    max_num = 0
    for venta in ventas:
        try:
            num = int(venta.venta_nro_documento.split("-")[1])
            max_num = max(max_num, num)
        except:
            continue

    nuevo_num = max_num + 1
    nro_documento = f"{tipo_cod_prefijo}-{nuevo_num:08d}"

    metodo_pago_id = TblMetodoPago.objects.filter(metodo_pago_descrip='efectivo').values_list('metodo_pago_id', flat=True).first()
    if metodo_pago_id is None:
        raise ValueError("No se encontró metodo de pago registrado")
    
    usuario_id = TblUsuario.objects.filter(username='venta-online').values_list('id', flat=True).first()
    
    if usuario_id is None:
        raise ValueError("No se encontró vendedor registrado")

    # Comisión de Mercado Pago: informa el monto CON IGV; sin IGV = monto / 1.18 y el IGV es crédito fiscal
    comision_sin_igv = comision_igv = pago_id = None
    if pago:
        pago_id = str(pago['id'])
        comision_sin_igv = (pago['comision'] / Decimal('1.18')).quantize(Decimal('0.01'))
        comision_igv = pago['comision'].quantize(Decimal('0.01')) - comision_sin_igv

    # ---- Crear venta ----
    venta = TblVenta.objects.create(
        venta_pago_id=pago_id,
        venta_comision=comision_sin_igv,
        venta_comision_igv=comision_igv,
        venta_fecha_venta=fch_act,
        venta_tipo_comprobante=tipo_comprobante,
        venta_nro_documento=nro_documento,
        venta_monto_efectivo=venta_total,
        venta_subtotal=venta_subtotal,
        venta_igv=igv,
        venta_costo_igv=venta_igv,
        venta_total=venta_total,
        venta_online = True,
        metodo_pago_id=metodo_pago_id,
        cliente_id=cliente_id,
        usuario_id=usuario_id
    )

    # si es factura, guardar datos en la venta
    if factura_tmp:
        venta.venta_cliente_ruc = factura_tmp['ruc']
        venta.venta_cliente_ruc_razon_social = factura_tmp['razon_social']
        # La factura ya no pide teléfono ni correo propios: se usan los del cliente (las sesiones anteriores aún pueden traerlos)
        venta.venta_cliente_ruc_telefono = factura_tmp.get('telefono') or cliente.cliente_telefono
        venta.venta_cliente_ruc_correo = factura_tmp.get('correo') or cliente.cliente_email
        venta.venta_cliente_ruc_direccion = factura_tmp['direccion']
        venta.save()

    # ---- Crear salida ----
    salida = TblSalida.objects.create(
        salida_fecha=fch_act,
        salida_num_doc=nro_documento,
        salida_subtotal=venta_subtotal,
        salida_igv=igv,
        salida_costo_igv=venta_igv,
        salida_costo_total=venta_total,
        salida_motivo='VENTA',
        salida_online = True,
        tipo_doc_almacen_id=tipo_doc_obj.tipo_doc_almacen_id,
        venta=venta,
        usuario_id=usuario_id
    )

    # ---- Crear venta detalle y descontar stock ----
    for item in carrito.values():
        prod_id = item["prod_id"]

        try:
            producto = TblProducto.objects.get(pk=prod_id)
        except TblProducto.DoesNotExist:
            raise ValueError(f"Producto con ID {prod_id} no existe")

        cantidad = int(item["cantidad"])
        subtotal_item = float(item["precio"]) * cantidad

        # Variante del ítem (color/talla). Los ítems del carrito anteriores a las variantes solo traían la talla.
        variante_id = item.get("variante_id")
        if not variante_id and item.get("talla"):
            antigua = TblProductoVariante.objects.filter(
                prod=producto, prod_var_estado=True, prod_var_color='', prod_var_talla=item["talla"]
            ).first()
            variante_id = antigua.pk if antigua else None
        variante = resolver_variante(producto, variante_id, cantidad)

        # Crear detalle-venta
        # obtener costo vigente al momento de vender (online)
        try:
            kv_online = TblKardex.objects.filter(prod_id=prod_id).first()
            costo_vigente_online = float(kv_online.kardex_precio_vigente) if kv_online else 0.0
        except Exception:
            costo_vigente_online = 0.0

        detventa = TblDetVenta.objects.create(
            venta=venta,
            prod_id=prod_id,
            prod_var=variante,
            det_venta_cantidad=cantidad,
            det_venta_precio_unitario=float(item['precio']),
            det_venta_subtotal=subtotal_item,
            det_venta_dcto=float(0),
            det_venta_total=subtotal_item,
            det_venta_precio_costo=costo_vigente_online
        )

        precio_salida = float(subtotal_item / cantidad if cantidad else 0)


        detSalida = TblDetSalida.objects.create(
            salida=salida,
            prod_id=prod_id,
            prod_var=variante,
            det_salida_cantidad=cantidad,
            det_salida_sub_total=subtotal_item,
            det_salida_precio_salida=precio_salida
        )

        # Contador de la variante (con sp_mover_variante, que valida el stock) y kardex del producto
        descontar_stock(producto, variante, cantidad, detSalida, fch_act)

    # El comprobante por correo se envía FUERA de esta transacción (ver enviar_comprobante_venta):
    # si Brevo falla no debe deshacerse una venta que ya se cobró.
    return venta


def enviar_comprobante_venta(venta, cliente, email_fact_tmp=None):
    """Genera el PDF del comprobante y lo envía por correo. Lanza excepción si algo falla."""
    det_venta = TblDetVenta.objects.filter(venta=venta).select_related('prod', 'prod_var')
    total_letras = numero_a_letras(venta.venta_total)
    det_venta, relleno_altura = preparar_detalle_pdf(venta, det_venta)
    context = {
        'venta': venta,
        'detalle_venta': det_venta,
        'financiamiento': None,
        'detalle_financiamiento': [],
        'descuento_total': float(0),
        'total_letras': total_letras,
        'relleno_altura': relleno_altura,
        'logo_path': ruta_logo_pdf(),
    }
    template = render_to_string('tienda/venta_pdf.html', context)
    pdf_file = BytesIO()
    pdf = pisa.CreatePDF(template, dest=pdf_file)
    
    emails = [cliente.cliente_email]
    if email_fact_tmp is not None and email_fact_tmp not in emails:
        emails.append(email_fact_tmp)

    if not pdf.err:
        pdf_bytes = pdf_file.getvalue()
        send_mail_api(
            subject=f"Confirmación de compra #{venta.venta_nro_documento}",
            message=(
                f"Gracias por su compra,\n"
                f"adjuntamos su comprobante."
            ),
            recipient_list=emails,
            attachments=[
                {
                    "name": "comprobante_compra.pdf",
                    "content": base64.b64encode(pdf_bytes).decode("utf-8"),
                    "contentType": "application/pdf",
                }
            ]
        )
    else:
        raise ValueError("Error al generar el PDF")


def crear_preferencia(request):
    if request.method == "POST":
        # Para pagar hay que tener sesión de cliente (la pantalla ya lo pide; aquí se exige en el servidor)
        cliente = _cliente_actual(request)
        if cliente is None:
            return JsonResponse({"error": "Inicia sesión para continuar con tu compra.", "login_required": True}, status=401)
        request.session["cliente_id"] = cliente.cliente_id
        try:
            # SDK Mercado Pago
            sdk = mercadopago.SDK(settings.MP_ACCESS_TOKEN)

            carrito = request.session.get("carrito", [])

            if not carrito:
                return JsonResponse({"error": "El carrito está vacío"}, status=400)

            items = []
            for producto in carrito.values():
                items.append({
                    "title": producto["codigo"],
                    "description": " ".join(x for x in (producto['marca'], producto['modelo'], producto.get('color'), producto.get('talla')) if x),
                    "quantity": int(producto["cantidad"]),
                    "unit_price": float(producto["precio"]),
                    "currency_id": "PEN"
                })

            # Atar el pago a este carrito: el token viaja como external_reference y el total queda en la sesión.
            # Al volver, pago_exito exige que el pago traiga el mismo token y el mismo monto.
            total_carrito = sum(Decimal(str(i["unit_price"])) * i["quantity"] for i in items)
            ref = uuid.uuid4().hex
            request.session["mp_pref"] = {"ref": ref, "total": str(total_carrito)}
            request.session.modified = True

            preference_data = {
                "items": items,
                "external_reference": ref,
                "back_urls": {
                    "success": request.build_absolute_uri(reverse("pago_exito")),
                    "failure": request.build_absolute_uri(reverse("pago_error")),
                    "pending": request.build_absolute_uri(reverse("pago_pendiente"))
                },
                "payment_methods": {
                    "installments": 1 #,  # Solo 1 cuota
                    #"excluded_payment_types": [{"id": "ticket"}]  # Excluir pagos en efectivo
                }
            }
            # auto_return no funciona con URLs locales (Mercado Pago lo rechaza con localhost)
            host = request.get_host().split(":")[0]
            if host not in ("localhost", "127.0.0.1", "0.0.0.0") and not host.endswith(".local"):
                preference_data["auto_return"] = "approved"

            preference_response = sdk.preference().create(preference_data)
            #print("RESPUESTA MP:", preference_response)  # Para debug en consola

            if "response" not in preference_response or "id" not in preference_response["response"]:
                return JsonResponse({"error": "No se pudo crear la preferencia"}, status=500)

            preference = preference_response["response"]

            return JsonResponse({"id": preference["id"]})

        except Exception as e:
            print("ERROR creando preferencia:", e)
            traceback.print_exc()
            return JsonResponse({"error": str(e)}, status=500)
    
def verificar_pago_mp(payment_id):
    """Consulta el pago a Mercado Pago (solo ve pagos de nuestra cuenta) y devuelve lo que necesita la venta.
    `comision` es lo que cobra Mercado Pago CON IGV (fee_details); si el pago no la trae se estima con la tarifa
    de settings (MP_COMISION_*) y `comision_estimada` queda en True."""
    sdk = mercadopago.SDK(settings.MP_ACCESS_TOKEN)
    r = sdk.payment().get(int(payment_id))
    if r.get("status") != 200:
        raise ValueError(f"Mercado Pago no devolvió el pago {payment_id} (HTTP {r.get('status')})")
    p = r["response"]
    monto = Decimal(str(p.get("transaction_amount") or 0))
    comision = sum(
        (Decimal(str(f.get("amount") or 0)) for f in (p.get("fee_details") or []) if f.get("fee_payer") == "collector"),
        Decimal("0"),
    )
    estimada = False
    if comision <= 0 and p.get("status") == "approved":
        estimada = True
        comision = (monto * Decimal(str(settings.MP_COMISION_PORCENTAJE)) / 100 + Decimal(str(settings.MP_COMISION_FIJA))) * Decimal("1.18")
        print(f"AVISO: el pago {payment_id} no trae fee_details; comisión estimada {comision:.2f}")
    return {
        "id": str(p.get("id")),
        "status": p.get("status"),
        "currency": p.get("currency_id"),
        "monto": monto,
        "ref": p.get("external_reference"),
        "comision": comision.quantize(Decimal("0.01")),
        "comision_estimada": estimada,
    }


def _error_pago(request, mensaje):
    return render(request, "catalogo/pago_error.html", {"error": mensaje})


def pago_exito(request):
    # La venta solo se registra con un pago APROBADO en Mercado Pago, que corresponda a este carrito y
    # que no se haya usado antes. Abrir esta URL a mano (sin pago) no registra nada.
    payment_id = str(request.GET.get("payment_id") or request.GET.get("collection_id") or "")
    if not payment_id.isdigit():
        return _error_pago(request, "No recibimos la confirmación del pago de Mercado Pago.")

    # Un pago ya registrado no se vuelve a registrar (recarga de la página, segunda pestaña)
    existente = TblVenta.objects.filter(venta_pago_id=payment_id).first()
    if existente:
        return render(request, "catalogo/pago_exito.html", {"venta": existente, "correo_enviado": True})

    aviso_pago = f" Si te cobraron, guarda el N° de pago {payment_id} y comunícate con nosotros."
    try:
        pago = verificar_pago_mp(payment_id)
    except Exception as e:
        print("Error verificando pago MP:", e)
        return _error_pago(request, "No pudimos confirmar tu pago con Mercado Pago." + aviso_pago)

    if pago["status"] in ("pending", "in_process", "authorized"):
        return redirect("pago_pendiente")
    if pago["status"] != "approved":
        return _error_pago(request, "El pago no fue aprobado.")

    pref = request.session.get("mp_pref") or {}
    carrito = request.session.get("carrito") or {}
    total_pref = Decimal(pref.get("total", "0"))
    total_carrito = sum((Decimal(str(i["precio"])) * int(i["cantidad"]) for i in carrito.values()), Decimal("0"))
    if (
        not pref
        or pago["ref"] != pref.get("ref")
        or pago["currency"] != "PEN"
        or abs(pago["monto"] - total_pref) > Decimal("0.01")
        or abs(total_carrito - total_pref) > Decimal("0.01")
    ):
        print(f"Pago {payment_id} no coincide con el carrito: pago={pago['monto']} pref={total_pref} carrito={total_carrito}")
        return _error_pago(request, "El pago no coincide con el carrito de esta sesión." + aviso_pago)

    # La compra se registra solo con la sesión del cliente iniciada (si caducó, no se pierde el pago: queda el aviso con su N°)
    cliente = _cliente_actual(request)
    if cliente is None:
        return _error_pago(request, "Tu sesión expiró. Inicia sesión con tu cuenta para registrar la compra." + aviso_pago)

    try:
        # Datos de la sesión que el comprobante necesita (antes de limpiarla)
        factura_tmp = request.session.get('factura_tmp')

        # La venta queda confirmada en BD al volver (transacción propia)
        venta = registrar_venta(request, pago)

        # limpiar carrito
        for clave in ("carrito", "factura_tmp", "mp_pref"):
            request.session.pop(clave, None)

        request.session['carrito_total'] = 0

        request.session.modified = True

    except IntegrityError:
        # Dos solicitudes con el mismo pago a la vez: ya quedó registrado por la otra
        existente = TblVenta.objects.filter(venta_pago_id=payment_id).first()
        if existente:
            return render(request, "catalogo/pago_exito.html", {"venta": existente, "correo_enviado": True})
        return _error_pago(request, "No se pudo registrar la venta." + aviso_pago)
    except Exception as e:
        print("Error registrando venta:", e)
        return _error_pago(request, f"{e}.{aviso_pago}")

    # Comprobante por correo: un fallo (p. ej. Brevo) no debe afectar la venta ya cobrada
    correo_enviado = True
    try:
        enviar_comprobante_venta(
            venta, cliente,
            factura_tmp.get('correo') if factura_tmp else None,   # solo en sesiones anteriores; el comprobante va al correo del cliente
        )
    except Exception:
        correo_enviado = False
        traceback.print_exc()

    return render(request, "catalogo/pago_exito.html", {
        "venta": venta,
        "correo_enviado": correo_enviado,
    })
    

def pago_error(request):
    return render(request, "catalogo/pago_error.html")

def pago_pendiente(request):
    return render(request, "catalogo/pago_pendiente.html")


def test_smtp(request):
    try:
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
        server.starttls()
        server.login("nexusmotossac@gmail.com", "tu_app_password")
        return HttpResponse("✅ Conexión exitosa con Gmail SMTP")
    except Exception as e:
        return HttpResponse(f"❌ Error: {e}")