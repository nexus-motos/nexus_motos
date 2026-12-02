import os
import tempfile
import time
import uuid
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import get_object_or_404, render, redirect

from django.conf import settings
from django.core.files import File
from .forms import LoginForm, RegistroUsuarioForm, ArticuloForm, ArticuloEditarForm, ProveedorForm, ClienteForm, EditarUsuarioForm
from .imagenes import procesar_imagen, ImagenInvalida, RESOLUCION_RECOMENDADA
from .models import TblImagen, TblProductoImagen, TblComprobantePago, TblUsuario, TblProducto, TblProveedor, TblCliente, TblVenta, TblDetVenta, TblEntrada,TblTipoDocAlmacen, TblDetEntrada, TblMetodoPago, TblSalida, TblDetSalida, TblFinanciamiento, TblDetFinanciamiento, TblTipoUsuario, TblCargo, TblKardex, TblProductoSerie, TblOpcion, TblProductoVariante, TblDetEntradaVariante, VwPrecioVentaVigencia
from django.contrib import messages
from django.core.paginator import Paginator
from datetime import datetime, date, timedelta
from django.utils import timezone
from django.db.models import Max, Sum, Q, F, Value, Count, Case, When, IntegerField, DateTimeField
from django.db.models.functions import Coalesce, Concat
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.db import transaction, connection, InternalError
from decimal import Decimal
from django.template.loader import render_to_string
from django.template.loader import get_template
from django.urls import reverse
from django.utils.http import urlencode
from xhtml2pdf import pisa
from num2words import num2words
from django.contrib.auth.hashers import make_password
from utils.email import send_mail_api
from utils.pdf_venta import preparar_detalle_pdf, ruta_logo_pdf
import random
import re
import string
import json
import traceback

import requests
from django.http import JsonResponse, HttpResponse, HttpResponseForbidden, HttpResponseBadRequest, HttpResponseNotModified, HttpResponseRedirect, Http404
from django.templatetags.static import static
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

from django.contrib.auth import get_user_model
from django.utils.dateparse import parse_datetime, parse_date

from .variables_utils import MARGEN_MINIMO, IGV_FACTOR, precio_publico, margen_precio_redondeado, aplicar_redondeo_kardex
from .variantes import (orden_talla, mover_variante, tiene_variantes, resumen_stock, resolver_variante, descontar_stock,
                        variantes_para_venta, ErrorVariantes, CLAVE_ORDEN_TALLAS)
from django.core.cache import cache
from .permisos import requiere, puede
from collections import defaultdict, OrderedDict


User = get_user_model()

# Create your views here.
# Permisos por cargo: ver tienda/permisos.py (@requiere('permiso'))

# ---------- Helpers ----------
def month_label(dt):
    meses = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    return f"{meses[dt.month-1]} {dt.year}"

def parse_date(s):
    return datetime.strptime(s, "%Y-%m-%d")

def inicio_dia(s):
    """'YYYY-MM-DD' -> 00:00 de ese día en la zona horaria activa (Lima), como datetime aware.
    Se usa con __gte/__lt en vez de __date: MySQL no tiene tablas de zonas y CONVERT_TZ devolvería NULL."""
    return timezone.make_aware(parse_date(s))

def fin_dia_exclusivo(s):
    """'YYYY-MM-DD' -> 00:00 del día siguiente (cota superior exclusiva para __lt)."""
    return timezone.make_aware(parse_date(s) + timedelta(days=1))


@requiere('dashboard')
def home(request):
    """Dashboard compacto: solo entrega el rango de fechas por defecto (mes actual).
    Los datos se cargan vía /api/dashboard/summary/ y /api/dashboard/state/."""
    hoy = timezone.localdate()
    inicio_mes = hoy.replace(day=1)
    context = {
        "menu_padre": "home",
        "default_start": inicio_mes.strftime("%Y-%m-%d"),
        "default_end": hoy.strftime("%Y-%m-%d"),
    }
    return render(request, 'tienda/home.html', context)


def _var_pct(actual, anterior):
    """% de variación de 'actual' respecto a 'anterior'. Sin período anterior, no hay variación que mostrar."""
    if not anterior:
        return 0.0
    return round((actual - anterior) * 100.0 / anterior, 2)


def _kpis_rango(start_dt, end_dt):
    """KPIs de ventas/utilidad/compras entre [start_dt, end_dt)."""
    ventas_agg = TblVenta.objects.filter(
        venta_fecha_venta__gte=start_dt, venta_fecha_venta__lt=end_dt, venta_eliminado=False
    ).aggregate(monto=Sum("venta_total"), cantidad=Count("venta_id"), comision=Sum("venta_comision"))
    ventas_monto = float(ventas_agg["monto"] or 0)
    ventas_cantidad = ventas_agg["cantidad"] or 0

    util_agg = TblDetVenta.objects.filter(
        venta__venta_fecha_venta__gte=start_dt, venta__venta_fecha_venta__lt=end_dt, venta__venta_eliminado=False
    ).aggregate(
        ingreso=Sum('det_venta_total'),
        costo=Sum(F('det_venta_cantidad') * F('det_venta_precio_costo')),
    )
    ingreso = float(util_agg['ingreso'] or 0)
    costo = float(util_agg['costo'] or 0)
    # Utilidad NETA: el costo del kardex ya es sin IGV y se resta la comisión de la pasarela (sin IGV: el IGV de
    # la comisión es crédito fiscal). Las ventas de tienda no tienen comisión (NULL = 0).
    utilidad = ingreso / float(IGV_FACTOR) - costo - float(ventas_agg["comision"] or 0)

    compras = float(TblEntrada.objects.filter(
        entrada_fecha__gte=start_dt, entrada_fecha__lt=end_dt, entrada_anulada=False
    ).aggregate(s=Sum("entrada_costo_total"))["s"] or 0)

    return {
        "ventas_monto": ventas_monto,
        "ventas_cantidad": ventas_cantidad,
        "utilidad": utilidad,
        "compras": compras,
    }


def _serie_ventas_utilidad(start_date, end_date, start_dt, end_dt):
    """Serie ventas+utilidad para el gráfico combinado: por día si el rango cabe en ~1 mes,
    por mes si es mayor. Se agrupa en Python con timezone.localtime(), no con TruncDate/TruncMonth:
    MySQL no tiene tablas de zonas y CONVERT_TZ (lo que usa Trunc con USE_TZ) devuelve NULL."""
    by_month = (end_date - start_date).days + 1 > 31
    buckets = OrderedDict()

    if by_month:
        cur = start_date.replace(day=1)
        tope = end_date.replace(day=1)
        while cur <= tope:
            buckets[cur.strftime("%Y-%m")] = {"ventas": 0.0, "utilidad": 0.0, "label": month_label(cur)}
            cur = date(cur.year + 1, 1, 1) if cur.month == 12 else date(cur.year, cur.month + 1, 1)
    else:
        cur = start_date
        while cur <= end_date:
            buckets[cur.strftime("%Y-%m-%d")] = {"ventas": 0.0, "utilidad": 0.0, "label": cur.strftime("%d %b")}
            cur += timedelta(days=1)

    def bucket_key(dt):
        local = timezone.localtime(dt)
        return local.strftime("%Y-%m") if by_month else local.strftime("%Y-%m-%d")

    ventas_qs = TblVenta.objects.filter(
        venta_fecha_venta__gte=start_dt, venta_fecha_venta__lt=end_dt, venta_eliminado=False
    ).only("venta_id", "venta_fecha_venta", "venta_total", "venta_comision")
    for v in ventas_qs:
        key = bucket_key(v.venta_fecha_venta)
        if key in buckets:
            buckets[key]["ventas"] += float(v.venta_total)
            buckets[key]["utilidad"] -= float(v.venta_comision or 0)   # utilidad neta: resta la comisión de la pasarela

    det_qs = TblDetVenta.objects.filter(
        venta__venta_fecha_venta__gte=start_dt, venta__venta_fecha_venta__lt=end_dt, venta__venta_eliminado=False
    ).select_related("venta").only(
        "det_venta_total", "det_venta_cantidad", "det_venta_precio_costo", "venta__venta_fecha_venta",
    )
    for d in det_qs:
        key = bucket_key(d.venta.venta_fecha_venta)
        if key in buckets:
            ingreso = float(d.det_venta_total)
            costo = float(d.det_venta_cantidad) * float(d.det_venta_precio_costo)
            buckets[key]["utilidad"] += ingreso / float(IGV_FACTOR) - costo

    return {
        "granularidad": "mes" if by_month else "dia",
        "labels": [b["label"] for b in buckets.values()],
        "ventas": [round(b["ventas"], 2) for b in buckets.values()],
        "utilidad": [round(b["utilidad"], 2) for b in buckets.values()],
    }


# ---------- API: resumen del dashboard (KPIs + gráfico + top 5 + canal) ----------
@requiere('dashboard')
def api_dashboard_summary(request):
    """GET start=YYYY-MM-DD, end=YYYY-MM-DD (default: 1er día del mes actual -> hoy).
    KPIs del rango con variación vs. período anterior equivalente, serie para el
    gráfico combinado (ventas+utilidad), top 5 productos, ventas por tipo de producto,
    canal de venta y entregas online. Sustituye a api_dashboard_overview + api_dashboard_filter."""
    hoy = timezone.localdate()
    start_s = request.GET.get("start") or hoy.replace(day=1).strftime("%Y-%m-%d")
    end_s = request.GET.get("end") or hoy.strftime("%Y-%m-%d")
    try:
        start_date = parse_date(start_s).date()
        end_date = parse_date(end_s).date()
    except Exception:
        return HttpResponseBadRequest("Formato de fecha inválido. Use YYYY-MM-DD.")
    if end_date < start_date:
        return HttpResponseBadRequest("La fecha fin no puede ser menor que la fecha inicio.")

    start_dt = inicio_dia(start_s)
    end_dt = fin_dia_exclusivo(end_s)

    dias_rango = (end_date - start_date).days + 1
    prev_end_date = start_date - timedelta(days=1)
    prev_start_date = prev_end_date - timedelta(days=dias_rango - 1)
    prev_start_dt = inicio_dia(prev_start_date.strftime("%Y-%m-%d"))
    prev_end_dt = fin_dia_exclusivo(prev_end_date.strftime("%Y-%m-%d"))

    actual = _kpis_rango(start_dt, end_dt)
    anterior = _kpis_rango(prev_start_dt, prev_end_dt)

    serie = _serie_ventas_utilidad(start_date, end_date, start_dt, end_dt)

    # Top 5 productos (prod_nombre es una @property, no una columna: no sirve en .values(); se agrupa por prod_id)
    top_prod_agg = list(
        TblDetVenta.objects.filter(
            venta__venta_fecha_venta__gte=start_dt, venta__venta_fecha_venta__lt=end_dt, venta__venta_eliminado=False
        ).exclude(prod_id__isnull=True)
        .values("prod_id").annotate(cantidad=Sum("det_venta_cantidad")).order_by("-cantidad")[:5]
    )
    productos_map = {p.prod_id: p for p in TblProducto.objects.filter(prod_id__in=[r["prod_id"] for r in top_prod_agg])}
    max_cant_prod = max((r["cantidad"] for r in top_prod_agg), default=0) or 1
    top_productos = [
        {
            "nombre": productos_map[r["prod_id"]].prod_nombre if r["prod_id"] in productos_map else f"Prod {r['prod_id']}",
            "cantidad": r["cantidad"],
            "pct": round(r["cantidad"] * 100.0 / max_cant_prod, 1),
        }
        for r in top_prod_agg
    ]

    # Ventas por tipo de producto (MOTOCICLETA/ACCESORIO), por cantidad vendida en el rango
    por_grupo = {"MOTOCICLETA": 0, "ACCESORIO": 0}
    det_tipo = TblDetVenta.objects.filter(
        venta__venta_fecha_venta__gte=start_dt, venta__venta_fecha_venta__lt=end_dt, venta__venta_eliminado=False
    ).exclude(prod_id__isnull=True).select_related("prod").only("det_venta_cantidad", "prod__prod_grupo")
    for d in det_tipo:
        grupo = (d.prod.prod_grupo or "").upper()
        if grupo in por_grupo:
            por_grupo[grupo] += int(d.det_venta_cantidad)

    max_grupo = max(por_grupo.values()) or 1
    ventas_por_tipo = [
        {"nombre": "Motocicletas", "cantidad": por_grupo["MOTOCICLETA"], "pct": round(por_grupo["MOTOCICLETA"] * 100.0 / max_grupo, 1)},
        {"nombre": "Accesorios", "cantidad": por_grupo["ACCESORIO"], "pct": round(por_grupo["ACCESORIO"] * 100.0 / max_grupo, 1)},
    ]

    # Canal de venta y entregas online, desde TblVenta (venta_online/venta_online_entregado)
    canal_counts = TblVenta.objects.filter(
        venta_fecha_venta__gte=start_dt, venta_fecha_venta__lt=end_dt, venta_eliminado=False
    ).aggregate(
        tienda=Count("venta_id", filter=Q(venta_online=False)),
        online=Count("venta_id", filter=Q(venta_online=True)),
        online_entregado=Count("venta_id", filter=Q(venta_online=True, venta_online_entregado=True)),
    )
    tienda_n = canal_counts["tienda"] or 0
    online_n = canal_counts["online"] or 0
    online_entregado_n = canal_counts["online_entregado"] or 0
    total_canal = tienda_n + online_n
    pct_online = round(online_n * 100.0 / total_canal, 1) if total_canal else 0.0

    data = {
        "rango": {"start": start_s, "end": end_s},
        "kpis": {
            "ventas": {
                "monto": round(actual["ventas_monto"], 2),
                "cantidad": actual["ventas_cantidad"],
                "var_pct": _var_pct(actual["ventas_monto"], anterior["ventas_monto"]),
            },
            "utilidad": {
                "monto": round(actual["utilidad"], 2),
                "var_pct": _var_pct(actual["utilidad"], anterior["utilidad"]),
            },
            "compras": {
                "monto": round(actual["compras"], 2),
                "var_pct": _var_pct(actual["compras"], anterior["compras"]),
            },
        },
        "serie": serie,
        "top_productos": top_productos,
        "ventas_por_tipo": ventas_por_tipo,
        "canal": {"tienda": tienda_n, "online": online_n, "pct_online": pct_online},
        "entregas_online": {
            "entregado": online_entregado_n,
            "pendiente": max(0, online_n - online_entregado_n),
            "total": online_n,
        },
    }
    # Compras y utilidad son costos: solo se envían a quien tiene el permiso (Administrador y Compras)
    if not puede(request.user, 'ver_costos'):
        data["kpis"].pop("utilidad")
        data["kpis"].pop("compras")
        data["serie"].pop("utilidad", None)
    return JsonResponse(data)


# ---------- API: Estado de inventario (no depende de fecha) ----------
@requiere('dashboard')
def api_dashboard_state(request):
    """Estado de inventario vía Kardex. 'detalle' solo trae los artículos agotados/por agotar
    (los accionables), hasta 10, ordenados por stock ascendente, para el panel compacto del dashboard."""
    kardex = TblKardex.objects.select_related("prod").all()

    estado_counts = {"agotado": 0, "por_agotar": 0, "ok": 0}
    total_items = 0
    criticos = []

    for k in kardex:
        total_items += 1
        if k.kardex_stock_actual == 0:
            estado = "agotado"
        elif k.kardex_stock_actual <= k.kardex_stock_minimo:
            estado = "por_agotar"
        else:
            estado = "ok"
        estado_counts[estado] += 1
        if estado != "ok":
            criticos.append({
                "prod_id": k.prod_id,
                "nombre": k.prod.prod_nombre,
                "stock": k.kardex_stock_actual,
                "minimo": k.kardex_stock_minimo,
                "estado": estado,
            })

    criticos.sort(key=lambda it: it["stock"])
    percentages = {k: (round((v * 100.0 / total_items), 2) if total_items else 0) for k, v in estado_counts.items()}
    data = {
        "total": total_items,
        "counts": estado_counts,
        "percentages": percentages,
        "detalle": criticos[:10],
    }
    return JsonResponse(data)

def _redirect_post_login(user):
    """Destino del usuario autenticado según su estado y tipo."""
    if user.usuario_cambiopwd:
        return redirect('cambiar_contrasena')  # Vista temporal para cambio de contraseña

    tipo_usuario = user.tipo_usuario.tipo_usuario_descrip.lower()
    if tipo_usuario == 'cliente':
        return redirect('inicio')  # URL que corresponde a la tienda online
    return redirect('home')  # página interna para empleados/admin (personal autorizado)

@never_cache  # evita que el navegador muestre una copia vieja (con token CSRF caducado) al retroceder
def login_view(request):
    # Si ya hay sesión, no mostrar el login: llevarlo a su página
    if request.user.is_authenticated:
        return _redirect_post_login(request.user)

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            # Obtener los datos del formulario
            usuario = form.cleaned_data['usuario']
            password = form.cleaned_data['password']

            # Buscar el usuario de forma segura
            user_qs = TblUsuario.objects.filter(username=usuario)  #obtiene todos los registros que coinciden con el username
            if user_qs.exists():
                if user_qs.count() > 1:
                    form.add_error('usuario', 'Hay múltiples usuarios con este nombre. Contacta al administrador.')
                else:
                    # Intentamos autenticar (validar contraseña)
                    user = authenticate(request, username=usuario, password=password)
                    if user is not None:
                        login(request, user)
                        request.session['id'] = user.id     # Se puede usar user.usuario_id si se prefiere
                        
                        try:
                            cliente = TblCliente.objects.get(usuario=user)
                            request.session['cliente_id'] = cliente.cliente_id
                        except TblCliente.DoesNotExist:
                            request.session['cliente_id'] = None

                        return _redirect_post_login(user)

                    else:
                        usuario_bd = user_qs.first()
                        # authenticate() rechaza a los usuarios inactivos: se avisa solo si la contraseña es correcta
                        if not usuario_bd.is_active and usuario_bd.check_password(password):
                            form.add_error('usuario', 'Tu cuenta está inactiva. Contacta al administrador.')
                        else:
                            form.add_error('password', 'Contraseña incorrecta') # Añadir error para la contraseña incorrecta
                        #form.add_error(None, 'Contraseña incorrecta')
            else:
                form.add_error('usuario', 'El nombre de usuario no existe')
    else:
        form = LoginForm()

    return render(request, 'tienda/login.html', {'form': form})

def recuperar_cuenta(request):
    # Generar contraseña aleatoria
    def generar_contrasena():
        return ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    
    if request.method == 'POST':
        correo = request.POST.get('correo', '').strip()

        usuarios = TblUsuario.objects.filter(usuario_email=correo)

        if not usuarios.exists():
            return JsonResponse({'error': 'No existe ningún usuario con ese correo.'})

        if usuarios.count() > 1:
            return JsonResponse({'error': 'Hay múltiples usuarios con ese correo. Contacta al administrador.'})

        user = usuarios.first()
        
        # Generar nueva contraseña aleatoria
        nueva_pwd = generar_contrasena()

        # Si el correo no sale, se conserva la contraseña anterior (la nueva nadie la conocería)
        try:
            with transaction.atomic():
                user.password = make_password(nueva_pwd)
                user.usuario_cambiopwd = True
                user.save()

                send_mail_api(
                    subject='Recuperación de cuenta - Nexus Motos',
                    message=f'Su usuario es: {user.username}\nNueva contraseña: {nueva_pwd}',
                    recipient_list=[correo],
                )
            return JsonResponse({'ok': True, 'mensaje': f'Se envió un correo a {correo} con sus credenciales.'})
        except Exception as e:
            traceback.print_exc()
            mensaje = 'Error al enviar el correo. Intente más tarde.'
            if settings.DEBUG:  # en desarrollo mostrar la causa real (p. ej. falta BREVO_API_KEY)
                mensaje += f' [DEBUG: {e}]'
            return JsonResponse({'error': mensaje})

    # 👇 Si es GET, mostrar el formulario HTML
    return render(request, 'tienda/recuperar_cuenta.html')

def signoup (request):
    logout(request) 
    return redirect('home')

@require_GET
@requiere('ventas')
def consultar_dni(request):
    dni = request.GET.get('dni')
    if not dni:
        return JsonResponse({'success': False, 'error': 'DNI no proporcionado.'})
    
    try:
        url = f"https://api.factiliza.com/v1/dni/info/{dni}"
        headers = {'Authorization': f'Bearer {settings.FACTILIZA_TOKEN}'}
        response = requests.get(url, headers=headers)
        #print(response.text)
        if response.status_code == 200:
            data = response.json()
            return JsonResponse({
                'success': True,
                'nombres': data.get('data', {}).get('nombres'), #data['data']['nombres']
                'apellido_paterno': data.get('data', {}).get('apellido_paterno'),
                'apellido_materno': data.get('data', {}).get('apellido_materno'),
                'direccion': data.get('data', {}).get('direccion'),
            })
        else:
            return JsonResponse({'success': False, 'error': 'DNI no encontrado.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@require_GET
@requiere('compras')
def consultar_ruc(request):
    ruc = (request.GET.get('ruc') or '').strip()
    if not (ruc.isdigit() and len(ruc) == 11):
        return JsonResponse({'success': False, 'error': 'Ingrese un RUC de 11 dígitos.'})

    try:
        url = f"https://api.factiliza.com/v1/ruc/info/{ruc}"
        headers = {'Authorization': f'Bearer {settings.FACTILIZA_TOKEN}'}
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json().get('data') or {}
            if not data.get('nombre_o_razon_social'):
                return JsonResponse({'success': False, 'error': 'RUC no encontrado.'})
            return JsonResponse({
                'success': True,
                'razon_social': data.get('nombre_o_razon_social'),
                'departamento': data.get('departamento'),
                'provincia': data.get('provincia'),
                'distrito': data.get('distrito'),
                'direccion': data.get('direccion'),
                'estado': data.get('estado'),
                'condicion': data.get('condicion'),
            })
        return JsonResponse({'success': False, 'error': 'RUC no encontrado.'})
    except requests.RequestException:
        return JsonResponse({'success': False, 'error': 'No se pudo conectar con el servicio de consulta. Intente nuevamente.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

#### VARIABLES ####
# variable editable -> campo de TblKardex (stock_minimo se habilitará después)
VARIABLES_KARDEX = {'utilidad': 'kardex_porcentaje_utilidad', 'stock_minimo': 'kardex_stock_minimo'}


def _parse_margen(valor):
    try:
        margen = Decimal(str(valor)).quantize(Decimal('0.01'))
    except Exception:
        return None
    return margen if 0 < margen < 100 else None


@requiere('configuracion')
def variables(request):
    kardex = TblKardex.objects.select_related('prod').order_by('prod__prod_tipo', 'prod__prod_marca', 'prod__prod_modelo')
    filas = []
    for k in kardex:
        precio = k.precio_venta
        filas.append({
            'id': k.prod_id,
            'codigo': k.prod.prod_codigo_interno,
            'marca': k.prod.prod_marca,
            'modelo': k.prod.prod_modelo,
            'costo': k.kardex_precio_vigente,
            'margen': k.kardex_porcentaje_utilidad,
            'precio': precio,
            'utilidad_monto': Decimal(str(precio)) / IGV_FACTOR - k.kardex_precio_vigente,
            'stock_minimo': k.kardex_stock_minimo,
            'stock_actual': k.kardex_stock_actual,
        })
    context = {
        'breadcrumbs': [['Variables', '']],
        'menu_padre': 'accesos',
        'menu_hijo': 'variables',
        'filas': filas,
        'margen_minimo': MARGEN_MINIMO,
        'listas': _listas_para_variables(),
        'tipos_marca': TblOpcion.objects.filter(opcion_lista=TblOpcion.TIPO, opcion_estado=True),
    }
    return render(request, 'tienda/variables.html', context)


def _calcular_utilidad(kardex, margen, usar_redondeo):
    """Devuelve (margen_a_guardar, precio_resultante) para un kardex."""
    costo = kardex.kardex_precio_vigente
    if usar_redondeo:
        margen = margen_precio_redondeado(costo, margen)
    return margen, precio_publico(costo, margen)


@require_POST
@requiere('configuracion')
def variables_preview(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'message': 'Solicitud inválida.'}, status=400)
    margen = _parse_margen(data.get('margen'))
    if margen is None:
        return JsonResponse({'message': 'El margen debe estar entre 0 y 100.'}, status=400)
    ids = data.get('producto_ids') or []
    kardex = TblKardex.objects.filter(prod_id__in=ids)
    resultado = {}
    for k in kardex:
        costo = k.kardex_precio_vigente
        _, p = _calcular_utilidad(k, margen, False)
        mm, pm = _calcular_utilidad(k, margen, True)
        resultado[k.prod_id] = {
            'precio': str(p),
            'margen': str(margen),
            'utilidad': str((p / IGV_FACTOR - costo).quantize(Decimal('0.01'))),
            'precio_redondeado': str(pm),
            'margen_redondeado': str(mm),
            'utilidad_redondeado': str((pm / IGV_FACTOR - costo).quantize(Decimal('0.01'))),
        }
    return JsonResponse({'datos': resultado})


@require_POST
@requiere('configuracion')
def variables_actualizar(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'message': 'Solicitud inválida.'}, status=400)
    campo = VARIABLES_KARDEX.get(data.get('variable'))
    if not campo:
        return JsonResponse({'message': 'Variable no soportada.'}, status=400)
    es_stock = data.get('variable') == 'stock_minimo'
    if es_stock:
        valor = data.get('valor')
        if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= 9999:
            return JsonResponse({'message': 'El stock mínimo debe ser un entero entre 0 y 9999.'}, status=400)
    else:
        margen = _parse_margen(data.get('margen'))
        if margen is None:
            return JsonResponse({'message': 'El margen debe estar entre 0 y 100.'}, status=400)
        if margen < MARGEN_MINIMO and not data.get('permitir_menor'):
            return JsonResponse({'message': f'La utilidad no puede ser menor a {MARGEN_MINIMO}% sin desbloquear.'}, status=400)
    usar_redondeo = bool(data.get('usar_redondeo'))
    alcance = data.get('alcance')
    kardex = TblKardex.objects.all()
    if alcance == 'global':
        if not data.get('confirmar_global'):
            return JsonResponse({'message': 'Falta confirmar la actualización global.'}, status=400)
    elif alcance == 'individual':
        ids = data.get('producto_ids') or []
        if not ids:
            return JsonResponse({'message': 'Seleccione al menos un producto.'}, status=400)
        kardex = kardex.filter(prod_id__in=ids)
    else:
        return JsonResponse({'message': 'Alcance inválido.'}, status=400)

    with transaction.atomic():
        if es_stock:
            actualizados = kardex.update(**{campo: valor})
        elif usar_redondeo:
            actualizados = 0
            for k in kardex:
                nuevo, _ = _calcular_utilidad(k, margen, True)
                if nuevo < MARGEN_MINIMO and not data.get('permitir_menor'):
                    nuevo = margen  # el redondeo no debe bajar del piso
                TblKardex.objects.filter(pk=k.pk).update(**{campo: nuevo, 'kardex_margen_base': margen})
                actualizados += 1
        else:
            actualizados = kardex.update(**{campo: margen, 'kardex_margen_base': margen})
    return JsonResponse({'message': f'{actualizados} producto(s) actualizado(s).', 'actualizados': actualizados})


#### USUARIOS ####
@require_POST
@requiere('configuracion')
def cambiar_estado_usuario(request, id):
    usuario = get_object_or_404(TblUsuario, pk=id)
    # Evita que un administrador se bloquee a sí mismo (así siempre queda al menos un admin activo)
    if usuario.pk == request.user.pk:
        return JsonResponse({"message": "No puedes desactivar tu propia cuenta."}, status=400)

    usuario.is_active = not usuario.is_active
    usuario.save(update_fields=['is_active'])

    estado = "activado" if usuario.is_active else "desactivado"
    return JsonResponse({"message": f'Usuario "{usuario.username}" ha sido {estado} correctamente.'})

@requiere('configuracion')
def lista_usuarios(request):
    # Empleados (con cargo) y clientes (tienda online) se muestran por separado
    usuarios = TblUsuario.objects.select_related('tipo_usuario', 'cargo')
    empleados = usuarios.exclude(tipo_usuario__tipo_usuario_descrip__iexact='cliente')
    clientes = usuarios.filter(tipo_usuario__tipo_usuario_descrip__iexact='cliente').select_related('tblcliente')

    context = {
        'breadcrumbs': [['Usuarios', '']],
        'menu_padre': 'accesos',
        'menu_hijo': 'usuarios',
        'empleados': empleados,
        'clientes': clientes,
    }

    return render(request, 'tienda/lista_usuarios.html', context)

@require_GET
@requiere('configuracion')
def verificar_username(request):
    username = request.GET.get('username', '')
    existe = User.objects.filter(username__iexact=username).exists()
    return JsonResponse({'existe': existe})

@requiere('configuracion')
def verificar_datos(request):
    numDoc = request.GET.get('numDoc')
    email = request.GET.get('email')
    existeDoc = TblUsuario.objects.filter(usuario_nrodocumento=numDoc).exclude(tipo_usuario__tipo_usuario_descrip__iexact="cliente").exists() if numDoc else False
    existeEmail = TblUsuario.objects.filter(usuario_email=email).exclude(tipo_usuario__tipo_usuario_descrip__iexact="cliente").exists() if email else False

    return JsonResponse({'existsDoc': existeDoc, 'existsEmail': existeEmail})

@requiere('configuracion')
def agregar_usuario(request):
    if request.method == 'POST':
        form = RegistroUsuarioForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                usuario = form.save(commit=False)
                usuario.save()
                return redirect('lista_usuarios')
            except Exception as e:
                print(f'Error al guardar el usuario: {e}')  # Esto mostrará el error exacto
        else:
            print('Formulario inválido:', form.errors)
    else:
        form = RegistroUsuarioForm()

    context = {
        'breadcrumbs': [['Usuarios','/lista_usuarios/'],['Registro de nuevo usuario','']],
        'menu_padre': 'accesos',
        'menu_hijo': 'usuarios',
        'form': form,
    }
    return render(request, 'tienda/agregar_usuario.html', context)

@requiere('configuracion')
def editar_usuario(request, id):
    usuario = get_object_or_404(TblUsuario, id=id)

    # Los clientes no se editan aquí: el formulario no admite el tipo Cliente y los convertiría en personal por accidente
    if usuario.tipo_usuario.tipo_usuario_descrip.lower() == 'cliente':
        return HttpResponseForbidden("Los clientes administran su perfil en la tienda online.")

    # `editor` = quien edita: nadie cambia su propio cargo (ver EditarUsuarioForm)
    if request.method == 'POST':
        form = EditarUsuarioForm(request.POST, instance=usuario, editor=request.user)
        if form.is_valid():
            form.save()
            return redirect('lista_usuarios')
        else:
            print(form.errors)
    else:
        form = EditarUsuarioForm(instance=usuario, editor=request.user)

    context = {
        'breadcrumbs': [['Usuarios','/lista_usuarios/'],['Edición de usuario','']],
        'menu_padre': 'accesos',
        'menu_hijo': 'usuarios',
        'form': form,
        'usuario': usuario,
    }
    return render(request, 'tienda/editar_usuario.html', context)

@requiere('configuracion')
def detalle_usuario(request, id):
    usuario = get_object_or_404(TblUsuario, pk=id)
    
    context = {
        'breadcrumbs': [['Usuarios','/lista_usuarios/'],['Detalle de usuario','']],
        'menu_padre': 'accesos',
        'menu_hijo': 'usuarios',
        'usuario': usuario,
    }

    return render(request, 'tienda/detalle_usuario.html', context)

#### ARTICULOS ####
@requiere('almacen_ver')
def lista_articulos(request):
    productos = TblProducto.objects.all().select_related('tblkardex')
    
    for producto in productos:
        producto.precio_costo = None
        producto.precio_venta = None
        if hasattr(producto, 'tblkardex'):
            producto.stock_actual = producto.tblkardex.kardex_stock_actual
            producto.stock_minimo = producto.tblkardex.kardex_stock_minimo
            # Sin stock el costo promedio del kardex queda en 0: no se muestra precio
            if producto.stock_actual > 0:
                producto.precio_costo = producto.tblkardex.kardex_precio_vigente
                producto.precio_venta = producto.tblkardex.precio_venta
        else:
            producto.stock_actual = 0
            producto.stock_minimo = 0

    context = {
        'breadcrumbs': [['Productos', '']],
        'menu_padre': 'almacen',
        'menu_hijo': 'articulos',
        'productos': productos,
    }

    return render(request, 'tienda/lista_articulos.html', context)

@requiere('almacen_editar')
def verificar_articulo_existe(request):
    marca = request.GET.get('marca')
    modelo = request.GET.get('modelo')

    existe = TblProducto.objects.filter(prod_marca=marca, prod_modelo=modelo).exists()
    return JsonResponse({'existe': existe})

#### Imagen pendiente: si el formulario de artículo se rechaza, el navegador vaciaría el campo de archivo ####
# La imagen subida se guarda en una carpeta temporal (fuera de staticfiles) y se recuerda en la sesión con un token; el
# formulario lo reenvía en un campo oculto y, si no se elige otra imagen, se usa esa. Al guardar con éxito se descarta.
CARPETA_IMG_PENDIENTES = os.path.join(tempfile.gettempdir(), 'nexus_img_pendientes')
HORAS_IMG_PENDIENTE = 24


def _limpiar_imagenes_pendientes_viejas():
    limite = time.time() - HORAS_IMG_PENDIENTE * 3600
    for nombre in os.listdir(CARPETA_IMG_PENDIENTES):
        ruta = os.path.join(CARPETA_IMG_PENDIENTES, nombre)
        try:
            if os.path.isfile(ruta) and os.path.getmtime(ruta) < limite:
                os.remove(ruta)
        except OSError:
            pass


def _descartar_imagen_pendiente(request):
    datos = request.session.pop('img_pendiente', None)
    if datos and re.fullmatch(r'[0-9a-f]{32}', datos.get('token', '')):
        try:
            os.remove(os.path.join(CARPETA_IMG_PENDIENTES, datos['token']))
        except OSError:
            pass


def _guardar_imagen_pendiente(request, imagen):
    """Guarda la imagen subida como pendiente (reemplaza a la anterior) y devuelve {'token', 'nombre'}."""
    _descartar_imagen_pendiente(request)
    os.makedirs(CARPETA_IMG_PENDIENTES, exist_ok=True)
    _limpiar_imagenes_pendientes_viejas()
    token = uuid.uuid4().hex
    with open(os.path.join(CARPETA_IMG_PENDIENTES, token), 'wb') as destino:
        for chunk in imagen.chunks():
            destino.write(chunk)
    request.session['img_pendiente'] = {'token': token, 'nombre': imagen.name}
    return {'token': token, 'nombre': imagen.name}


def _imagen_pendiente(request):
    """La imagen pendiente de esta sesión si el token del formulario coincide y el archivo sigue existiendo; si no, None."""
    datos = request.session.get('img_pendiente')
    token = request.POST.get('imagen_pendiente', '')
    if not datos or token != datos.get('token') or not re.fullmatch(r'[0-9a-f]{32}', token):
        return None
    ruta = os.path.join(CARPETA_IMG_PENDIENTES, token)
    if not os.path.isfile(ruta):
        return None
    return {'token': token, 'nombre': datos['nombre'], 'ruta': ruta}


def _procesar_portada(imagen, pendiente):
    """Procesa la foto principal del artículo (tienda/imagenes.py) y devuelve (procesada, nombre_original); (None, None) si no hay
    foto nueva. `imagen` es la subida en esta petición; si no hay, se usa la pendiente de un intento anterior.
    Se llama ANTES de guardar el producto: si la foto no sirve (ImagenInvalida) no se crea ni se modifica nada."""
    if imagen:
        return procesar_imagen(imagen, 'PRODUCTO'), imagen.name
    if pendiente:
        with open(pendiente['ruta'], 'rb') as archivo:
            return procesar_imagen(File(archivo), 'PRODUCTO'), pendiente['nombre']
    return None, None


def _guardar_portada(producto, procesada, nombre_original=''):
    """Guarda (o reemplaza) la foto principal del producto en tbl_producto_imagen (prod_img_principal = 1, una por producto).
    Va dentro de la transacción que guarda el producto. La imagen ya no se escribe en staticfiles/: ahí se perdería al redesplegar
    en Railway."""
    TblProductoImagen.objects.filter(prod_id=producto.pk, prod_img_principal=True).delete()
    TblProductoImagen.objects.create(
        prod=producto, prod_img_nombre=(nombre_original or producto.prod_imagen or '')[:255], prod_img_datos=procesada['datos'],
        prod_img_miniatura=procesada['miniatura'], prod_img_mime=procesada['mime'], prod_img_hash=procesada['hash'],
        prod_img_orden=0, prod_img_estado=True, prod_img_principal=True, prod_img_alt=producto.prod_nombre[:120],
    )


@requiere('almacen_editar')
def agregar_articulos(request):
    if request.method == 'POST':
        imagen = request.FILES.get('imagen_archivo')
        pendiente = None if imagen else _imagen_pendiente(request)
        form = ArticuloForm(request.POST, request.FILES, imagen_pendiente=pendiente)
        if form.is_valid():
            try:
                portada, nombre_imagen = _procesar_portada(imagen, pendiente)   # antes de guardar: si la foto no sirve, no se crea el producto
                producto = form.save(commit=False)
                if nombre_imagen:
                    producto.prod_imagen = nombre_imagen  # nombre original: queda como respaldo; la foto vive en tbl_producto_imagen

                producto.prod_fecha_registro = timezone.now()
                with transaction.atomic():
                    producto.save()
                    form.guardar_variantes(producto)
                    if portada:
                        _guardar_portada(producto, portada)
                _descartar_imagen_pendiente(request)
                return redirect('lista_articulos')
            except ImagenInvalida as e:
                form.add_error('imagen_archivo', str(e))
            except Exception as e:
                print(f'Error al guardar el producto: {e}')  # Esto mostrará el error exacto
                messages.error(request, f'No se pudo guardar el producto: {e}')
        else:
            print('Formulario inválido:', form.errors)
        # Se vuelve a mostrar el formulario: el navegador vaciaría el campo de archivo, así que se recuerda la imagen elegida
        if imagen:
            form.recordar_imagen(**_guardar_imagen_pendiente(request, imagen))
    else:
        form = ArticuloForm()

    context = {
        'breadcrumbs': [['Productos','/lista_articulos/'],['Registro de nuevo producto','']],
        'menu_padre': 'almacen',
        'menu_hijo': 'articulos',
        'form': form,
    }

    return render(request, 'tienda/agregar_articulos.html', context)

@requiere('almacen_editar')
def editar_articulo(request, producto_id):
    producto = get_object_or_404(TblProducto, prod_id=producto_id)

    # Verificamos si el producto tiene una imagen
    tiene_imagen = bool(producto.prod_imagen)

    if request.method == 'POST':
        imagen = request.FILES.get('imagen_archivo')
        pendiente = None if imagen else _imagen_pendiente(request)
        form = ArticuloEditarForm(request.POST, request.FILES, instance=producto, tiene_imagen=tiene_imagen, imagen_pendiente=pendiente)

        if form.is_valid():
            try:
                portada, nombre_imagen = _procesar_portada(imagen, pendiente)   # antes de guardar: si la foto no sirve, no se modifica nada
            except ImagenInvalida as e:
                form.add_error('imagen_archivo', str(e))
                portada = None
            else:
                producto = form.save(commit=False)
                if nombre_imagen:
                    producto.prod_imagen = nombre_imagen  # nombre original: queda como respaldo; la foto vive en tbl_producto_imagen

                with transaction.atomic():
                    producto.save()
                    form.guardar_variantes(producto)
                    if portada:
                        _guardar_portada(producto, portada)
                _descartar_imagen_pendiente(request)
                print("Producto editado exitosamente")
                return redirect('lista_articulos')
        else:
            print("Formulario inválido:")
            print(form.errors)
        # Se vuelve a mostrar el formulario: se recuerda la imagen nueva elegida (el campo de archivo se vacía)
        if imagen:
            form.recordar_imagen(**_guardar_imagen_pendiente(request, imagen))
    else:
        form = ArticuloEditarForm(instance=producto, tiene_imagen=tiene_imagen)

    context = {
        'breadcrumbs': [['Productos','/lista_articulos/'],['Edición de producto','']],
        'menu_padre': 'almacen',
        'menu_hijo': 'articulos',
        'form': form,
        'producto': producto,
        'galeria': list(TblProductoImagen.galeria(producto.pk, solo_activas=False)),
        'max_galeria': TblProductoImagen.MAX_GALERIA,
    }

    return render(request, 'tienda/editar_articulo.html', context)

@requiere('almacen_ver')
def detalle_articulo(request, producto_id):
    producto = get_object_or_404(TblProducto, pk=producto_id)

    # Kardex: stock, costo y margen (puede no existir si el producto no tiene movimientos)
    kardex = TblKardex.objects.filter(prod=producto).first()
    precio_vigente = kardex.precio_venta if kardex else 0

    # Entradas / salidas: se suman los documentos registrados. No se usan kardex_cantidad_total_entrada/_salida:
    # sp_actualizar_kardex las sobrescribe con la cantidad del ÚLTIMO movimiento, no con el acumulado.
    total_entradas = TblDetEntrada.objects.filter(prod=producto, entrada__entrada_anulada=False).aggregate(
        total=Coalesce(Sum('det_entrada_cantidad'), 0))['total']
    total_salidas = TblDetSalida.objects.filter(prod=producto, salida__salida_eliminado=False).aggregate(
        total=Coalesce(Sum('det_salida_cantidad'), 0))['total']

    if kardex:
        if kardex.kardex_stock_actual == 0:
            estado_stock = 'Agotado'
        elif kardex.kardex_stock_actual <= kardex.kardex_stock_minimo:
            estado_stock = 'Por agotar'
        else:
            estado_stock = 'Disponible'
    else:
        estado_stock = 'Sin movimientos'

    # Ficha técnica: solo los campos con valor, según el tipo de producto
    # Sin tipo: se muestran ambos grupos (solo aparecen los campos con valor)
    campos_ficha = []
    if producto.prod_grupo != 'ACCESORIO':
        campos_ficha += [
            ('Motor', producto.prod_motor),
            ('Cilindrada', producto.prod_cilindrada),
            ('Potencia', producto.prod_potencia),
            ('Año de fabricación', producto.prod_aniofabricacion),
            ('Categoría', producto.prod_categoria),
            ('Freno delantero', producto.prod_freno_delantero),
            ('Freno posterior', producto.prod_freno_posterior),
            ('Neumático delantero', producto.prod_neumatico_delantero),
            ('Neumático posterior', producto.prod_neumatico_posterior),
            ('Suspensión delantera', producto.prod_suspension_delantera),
            ('Suspensión posterior', producto.prod_suspension_posterior),
            ('Rendimiento por galón', producto.prod_rendimiento_galon),
        ]
    if producto.prod_grupo != 'MOTOCICLETA':
        campos_ficha += [
            ('Tipo', producto.prod_tipo),
            ('Certificación', producto.prod_certificacion),
            ('Material', producto.prod_material),
        ]
    campos_ficha = [(etiqueta, valor) for etiqueta, valor in campos_ficha if valor]

    # Series (motos): todas las registradas por entrada, con su estado
    series = TblProductoSerie.objects.filter(
        det_entrada__prod=producto
    ).select_related('prod_var').order_by('prod_ser_nro_chasis') if producto.prod_grupo == 'MOTOCICLETA' else []

    # Variantes (color / talla): las activas primero
    variantes = sorted(
        producto.tblproductovariante_set.all(),
        key=lambda v: (not v.prod_var_estado, v.prod_var_color, orden_talla(v.prod_var_talla)),
    )
    # Accesorios: entradas / salidas de cada variante, sumadas de los documentos (desglose de cada entrada y salidas con esa
    # variante; no se cuentan las salidas eliminadas). El stock de la variante es un contador aparte (prod_var_stock).
    if producto.prod_grupo != 'MOTOCICLETA':
        entradas_var = dict(TblDetEntradaVariante.objects.filter(det_entrada__prod=producto, det_entrada__entrada__entrada_anulada=False)
                            .values_list('prod_var').annotate(total=Sum('cantidad')))
        salidas_var = dict(TblDetSalida.objects.filter(prod=producto, prod_var__isnull=False, salida__salida_eliminado=False)
                           .values_list('prod_var').annotate(total=Sum('det_salida_cantidad')))
        for v in variantes:
            v.entradas = entradas_var.get(v.pk, 0)
            v.salidas = salidas_var.get(v.pk, 0)
    # La suma del stock por variante debe igualar al kardex; si no, se ofrece distribuirlo
    _, suma_variantes, stock_kardex = resumen_stock(producto)
    desajuste = None
    if any(v.prod_var_estado for v in variantes) and stock_kardex is not None and suma_variantes != stock_kardex:
        desajuste = {'variantes': suma_variantes, 'kardex': stock_kardex}
    series_sin_color = sum(1 for s in series if s.prod_ser_estado == 1 and s.prod_var_id is None)
    hay_series_disponibles = any(s.prod_ser_estado == 1 for s in series)

    # Historial de precios: últimos periodos de vigencia (sin los de duración cero: el precio previo al redondeo)
    historial_precios = VwPrecioVentaVigencia.objects.filter(
        prod=producto
    ).filter(
        Q(fecha_fin__isnull=True) | Q(fecha_fin__gt=F('fecha_inicio'))
    ).order_by('-fecha_inicio')[:5]

    context = {
        'breadcrumbs': [['Productos','/lista_articulos/'],['Detalle de producto','']],
        'menu_padre': 'almacen',
        'menu_hijo': 'articulos',
        'producto': producto,
        'kardex': kardex,
        'total_entradas': total_entradas,
        'total_salidas': total_salidas,
        'precio_vigente': precio_vigente,
        'estado_stock': estado_stock,
        'campos_ficha': campos_ficha,
        'series': series,
        'variantes': variantes,
        'desajuste': desajuste,
        'series_sin_color': series_sin_color,
        'hay_series_disponibles': hay_series_disponibles,
        'historial_precios': historial_precios,
        'galeria': list(TblProductoImagen.galeria(producto.pk)),
    }

    return render(request, 'tienda/detalle_articulo.html', context)

@requiere('configuracion')
def distribuir_variantes(request, producto_id):
    """Reparte el stock que el producto ya tenía antes de las variantes:
      - Accesorios: se indica cuántas unidades hay de cada variante; la suma debe igualar al stock del kardex.
      - Motos: se asigna o corrige el color de las series disponibles (no vendidas). Si una serie no tenía color,
        la unidad pasa a contar en el stock de su color; si ya tenía uno y se elige otro, se mueve de un color
        a otro (sin alterar el total). Las series ya vendidas/extraídas no se pueden tocar aquí.
    No cambia el kardex: solo reparte lo que ya está contado."""
    producto = get_object_or_404(TblProducto, pk=producto_id)
    es_moto = producto.prod_grupo == 'MOTOCICLETA'
    variantes, suma, stock_kardex = resumen_stock(producto)
    if not variantes:
        messages.error(request, 'Este producto no tiene variantes activas.')
        return redirect('detalle_articulo', producto_id=producto.pk)

    series_disponibles = list(
        TblProductoSerie.objects.filter(det_entrada__prod=producto, prod_ser_estado=1).order_by('prod_ser_nro_chasis')
    ) if es_moto else []

    if request.method == 'POST':
        try:
            with transaction.atomic():
                if es_moto:
                    validos = {v.pk for v in variantes}
                    cambios = 0
                    for serie in series_disponibles:
                        valor = (request.POST.get(f'color_{serie.pk}') or '').strip()
                        if not valor:
                            continue
                        if not valor.isdigit() or int(valor) not in validos:
                            raise ValueError(f'El color elegido para el chasis {serie.prod_ser_nro_chasis} no es válido.')
                        nuevo_var_id = int(valor)
                        if nuevo_var_id == serie.prod_var_id:
                            continue
                        anterior_var_id = serie.prod_var_id
                        serie.prod_var_id = nuevo_var_id
                        serie.save(update_fields=['prod_var'])
                        if anterior_var_id:
                            mover_variante('SALIDA', anterior_var_id, 1)
                        mover_variante('ENTRADA', nuevo_var_id, 1)
                        cambios += 1
                    if not cambios:
                        raise ValueError('Elige un color distinto para al menos una serie.')
                    mensaje = f'Se actualizó el color de {cambios} serie(s).'
                else:
                    objetivo = stock_kardex or 0
                    nuevos = {}
                    for v in variantes:
                        texto = (request.POST.get(f'stock_{v.pk}') or '0').strip()
                        if not texto.isdigit():
                            raise ValueError(f'La cantidad de {v.prod_var_codigo} no es válida.')
                        nuevos[v.pk] = int(texto)
                    if sum(nuevos.values()) != objetivo:
                        raise ValueError(f'La suma por variante ({sum(nuevos.values())}) debe ser igual al stock del kardex ({objetivo}).')
                    for v in variantes:
                        diferencia = nuevos[v.pk] - v.prod_var_stock
                        if diferencia > 0:
                            mover_variante('ENTRADA', v.pk, diferencia)
                        elif diferencia < 0:
                            mover_variante('SALIDA', v.pk, -diferencia)
                    mensaje = 'Stock distribuido por variante.'
            messages.success(request, mensaje)
            return redirect('detalle_articulo', producto_id=producto.pk)
        except Exception as e:
            # El bloque atomic ya revirtió todo; se vuelve a mostrar la pantalla con el motivo.
            # Los objetos de `series_disponibles` pudieron mutarse en memoria antes del error: se recargan de la BD.
            messages.error(request, str(e.args[1]) if len(e.args) > 1 else str(e))
            variantes, suma, stock_kardex = resumen_stock(producto)
            if es_moto:
                series_disponibles = list(
                    TblProductoSerie.objects.filter(det_entrada__prod=producto, prod_ser_estado=1).order_by('prod_ser_nro_chasis')
                )

    context = {
        'breadcrumbs': [['Productos', '/lista_articulos/'], ['Detalle de producto', f'/articulo/{producto.pk}/'], ['Distribuir stock', '']],
        'menu_padre': 'almacen',
        'menu_hijo': 'articulos',
        'producto': producto,
        'es_moto': es_moto,
        'variantes': variantes,
        'suma_variantes': suma,
        'stock_kardex': stock_kardex or 0,
        'series_disponibles': series_disponibles,
    }
    return render(request, 'tienda/distribuir_variantes.html', context)


@require_POST
@requiere('almacen_editar')
def cambiar_estado_articulo(request, producto_id):
    producto = get_object_or_404(TblProducto, prod_id=producto_id)
    producto.prod_estado = not producto.prod_estado
    producto.save()

    estado = "activado" if producto.prod_estado else "desactivado"
    return JsonResponse({"message": f'Producto "{producto.prod_nombre}" ha sido {estado} correctamente.'})

#### LISTAS CONFIGURABLES (tbl_opcion; pestañas de Variables, solo administrador) ####
# Por lista: pestaña (también es el #ancla de la URL), títulos y regla del nombre. Sin comas: separan las categorías.
_LETRAS = 'A-ZÁÉÍÓÚÜÑ0-9'
LISTAS_CONFIG = {
    TblOpcion.COLOR: {'pestana': 'colores', 'titulo': 'Colores', 'singular': 'color',
                      'regex': re.compile(rf'^[{_LETRAS}][{_LETRAS} \-]{{1,39}}$'),
                      'regla': 'entre 2 y 40 caracteres: letras, números, espacios o guion',
                      'ayuda': 'Colores de las variantes de motos y accesorios.', 'ejemplo': 'Ej. NEGRO MATE'},
    TblOpcion.TALLA: {'pestana': 'tallas', 'titulo': 'Tallas', 'singular': 'talla',
                      # La talla va dentro del código de la variante (ACC-0007-ROJO-M): sin espacios ni guiones
                      'regex': re.compile(r'^[A-Z0-9]{1,10}$'), 'regla': 'hasta 10 letras o números, sin espacios',
                      'ayuda': 'Tallas de los accesorios, en el orden en que se muestran (usa las flechas para cambiarlo).',
                      'ejemplo': 'Ej. 3XL', 'ordenable': True},
    TblOpcion.TIPO: {'pestana': 'tipos', 'titulo': 'Tipos', 'singular': 'tipo',
                     'regex': re.compile(rf'^[{_LETRAS}][{_LETRAS} \-]{{1,44}}$'),
                     'regla': 'entre 2 y 45 caracteres: letras, números, espacios o guion',
                     'ayuda': 'Tipos de accesorio. MOTOCICLETA es del sistema: agrupa las marcas de motos.', 'ejemplo': 'Ej. CASACA'},
    TblOpcion.MARCA: {'pestana': 'marcas', 'titulo': 'Marcas', 'singular': 'marca',
                      'regex': re.compile(rf'^[{_LETRAS}][{_LETRAS} \-]{{0,44}}$'),
                      'regla': 'hasta 45 caracteres: letras, números, espacios o guion',
                      'ayuda': 'Cada marca pertenece a un tipo (las de motos, al tipo MOTOCICLETA).', 'ejemplo': 'Ej. LS2',
                      'con_padre': True},
    TblOpcion.CATEGORIA: {'pestana': 'categorias', 'titulo': 'Categorías', 'singular': 'categoría',
                          'regex': re.compile(rf'^[{_LETRAS}][{_LETRAS} \-]{{1,24}}$'),
                          'regla': 'entre 2 y 25 caracteres: letras, números, espacios o guion',
                          'ayuda': 'Categorías de las motos (cada moto puede tener hasta 3).', 'ejemplo': 'Ej. NAKED'},
}


def _uso_de_opciones(lista):
    """{clave: cuántos productos usan la opción} (clave = nombre en mayúsculas; en marcas, (tipo, marca))."""
    if lista in (TblOpcion.COLOR, TblOpcion.TALLA):
        campo = 'prod_var_color' if lista == TblOpcion.COLOR else 'prod_var_talla'
        filas = (TblProductoVariante.objects.filter(prod_var_estado=True).exclude(**{campo: ''})
                 .values_list(campo).annotate(n=Count('prod', distinct=True)))
        return {nombre.upper(): n for nombre, n in filas}
    uso = defaultdict(int)
    for tipo, marca, categorias in TblProducto.objects.values_list('prod_tipo', 'prod_marca', 'prod_categoria'):
        if lista == TblOpcion.TIPO:
            uso[(tipo or '').upper()] += 1
        elif lista == TblOpcion.MARCA:
            uso[((tipo or '').upper(), (marca or '').upper())] += 1
        else:
            for categoria in {c.strip().upper() for c in (categorias or '').split(',') if c.strip()}:
                uso[categoria] += 1
    return uso


def _listas_para_variables():
    """Una entrada por pestaña de lista, con sus opciones (cada una con `productos` = cuántos la usan)."""
    pestanas = []
    for lista, config in LISTAS_CONFIG.items():
        uso = _uso_de_opciones(lista)
        opciones = list(TblOpcion.objects.filter(opcion_lista=lista).select_related('opcion_padre'))
        if lista == TblOpcion.MARCA:
            opciones.sort(key=lambda o: (o.opcion_padre.opcion_orden, o.opcion_padre.opcion_nombre, o.opcion_orden, o.opcion_nombre))
        for opcion in opciones:
            clave = (opcion.opcion_padre.opcion_nombre.upper(), opcion.opcion_nombre.upper()) if opcion.opcion_padre else opcion.opcion_nombre.upper()
            opcion.productos = uso.get(clave, 0)
            opcion.de_sistema = lista == TblOpcion.TIPO and opcion.opcion_nombre == TblOpcion.TIPO_MOTOCICLETA
        pestanas.append({'lista': lista, **config, 'opciones': opciones})
    return pestanas


@require_POST
@requiere('configuracion')
def agregar_opcion(request, lista):
    config = LISTAS_CONFIG.get(lista)
    if config is None:
        return JsonResponse({'message': 'Lista no válida.'}, status=400)
    nombre = ' '.join((request.POST.get('nombre') or '').upper().split())
    if not config['regex'].match(nombre):
        return JsonResponse({'message': f'El nombre de la {config["singular"]} debe tener {config["regla"]}.'}, status=400)

    padre = None
    if config.get('con_padre'):
        padre = TblOpcion.objects.filter(pk=request.POST.get('padre') or 0, opcion_lista=TblOpcion.TIPO, opcion_estado=True).first()
        if padre is None:
            return JsonResponse({'message': 'Elige el tipo al que pertenece la marca.'}, status=400)

    hermanas = TblOpcion.objects.filter(opcion_lista=lista, opcion_padre=padre)
    # La comparación de la BD no distingue mayúsculas ni tildes
    if hermanas.filter(opcion_nombre=nombre).exists():
        donde = f' del tipo {padre.opcion_nombre}' if padre else ''
        return JsonResponse({'message': f'"{nombre}" ya existe en la lista{donde}.'}, status=400)
    orden = (hermanas.aggregate(m=Max('opcion_orden'))['m'] or 0) + 1
    TblOpcion.objects.create(opcion_lista=lista, opcion_nombre=nombre, opcion_padre=padre, opcion_orden=orden)
    if lista == TblOpcion.TALLA:
        cache.delete(CLAVE_ORDEN_TALLAS)
    return JsonResponse({'message': f'"{nombre}" agregado correctamente a {config["titulo"]}.'})


@require_POST
@requiere('configuracion')
def cambiar_estado_opcion(request, opcion_id):
    opcion = get_object_or_404(TblOpcion, pk=opcion_id)
    if opcion.opcion_lista == TblOpcion.TIPO and opcion.opcion_nombre == TblOpcion.TIPO_MOTOCICLETA:
        return JsonResponse({'message': 'El tipo MOTOCICLETA es del sistema (agrupa las marcas de motos) y no se desactiva.'}, status=400)
    opcion.opcion_estado = not opcion.opcion_estado
    opcion.save(update_fields=['opcion_estado'])
    estado = "activado" if opcion.opcion_estado else "desactivado"
    return JsonResponse({'message': f'"{opcion.opcion_nombre}" ha sido {estado} correctamente.'})


@require_POST
@requiere('configuracion')
def mover_opcion(request, opcion_id):
    """Sube o baja una opción de las listas ordenables (tallas) intercambiando su orden con la vecina."""
    opcion = get_object_or_404(TblOpcion, pk=opcion_id)
    if not LISTAS_CONFIG.get(opcion.opcion_lista, {}).get('ordenable'):
        return JsonResponse({'message': 'Esta lista no se ordena a mano.'}, status=400)
    with transaction.atomic():
        filas = list(TblOpcion.objects.select_for_update().filter(opcion_lista=opcion.opcion_lista, opcion_padre=opcion.opcion_padre))
        posicion = next(i for i, fila in enumerate(filas) if fila.pk == opcion.pk)
        vecina = posicion - 1 if request.POST.get('direccion') == 'subir' else posicion + 1
        if 0 <= vecina < len(filas):
            filas[posicion], filas[vecina] = filas[vecina], filas[posicion]
            for orden, fila in enumerate(filas, start=1):   # se renumera: el orden queda siempre 1..n
                if fila.opcion_orden != orden:
                    fila.opcion_orden = orden
                    fila.save(update_fields=['opcion_orden'])
    cache.delete(CLAVE_ORDEN_TALLAS)
    return JsonResponse({'message': 'Orden actualizado.'})


#### IMÁGENES (Configuración → Imágenes) ####
# tbl_imagen guarda solo los banners del carrusel del inicio del catálogo. Las fotos de los productos van en tbl_producto_imagen
# (TblProductoImagen) y usan el mismo procesamiento (tienda/imagenes.py).
def _enlace_valido(enlace):
    """Enlace opcional de un banner: ruta interna ('/catalogo/motos/') o URL http(s). Devuelve el enlace limpio o None."""
    enlace = (enlace or '').strip()
    if not enlace:
        return ''
    if enlace.startswith('/') and not enlace.startswith('//') or re.match(r'^https?://\S+$', enlace, re.IGNORECASE):
        return enlace
    return None


def _renumerar_carrusel():
    """Deja el orden de los banners del carrusel en 1..n sin huecos."""
    for orden, imagen in enumerate(TblImagen.objects.only('imagen_id', 'imagen_orden'), start=1):
        if imagen.imagen_orden != orden:
            imagen.imagen_orden = orden
            imagen.save(update_fields=['imagen_orden'])


def _renumerar_galeria(prod_id):
    """Deja el orden de la galería de un producto (sin la portada) en 1..n sin huecos."""
    filas = TblProductoImagen.objects.filter(prod_id=prod_id, prod_img_principal=False).only('prod_img_id', 'prod_img_orden')
    for orden, foto in enumerate(filas, start=1):
        if foto.prod_img_orden != orden:
            foto.prod_img_orden = orden
            foto.save(update_fields=['prod_img_orden'])


@requiere('configuracion')
def imagenes(request):
    banners = list(TblImagen.objects.defer('imagen_datos'))
    return render(request, 'tienda/imagenes.html', {
        'breadcrumbs': [['Imágenes', '']],
        'menu_padre': 'accesos',
        'menu_hijo': 'imagenes',
        'banners': banners,
        'max_carrusel': TblImagen.MAX_CARRUSEL,
        'recomendacion_carrusel': RESOLUCION_RECOMENDADA['CARRUSEL'],
    })


@require_POST
@requiere('configuracion')
def imagenes_subir(request):
    archivo = request.FILES.get('imagen')
    if not archivo:
        return JsonResponse({'message': 'Elige una imagen.'}, status=400)
    enlace = _enlace_valido(request.POST.get('enlace'))
    if enlace is None:
        return JsonResponse({'message': 'El enlace debe empezar con "/" (página del sitio) o con http:// o https://.'}, status=400)
    if TblImagen.objects.count() >= TblImagen.MAX_CARRUSEL:
        return JsonResponse({'message': f'Máximo {TblImagen.MAX_CARRUSEL} imágenes en el carrusel. Elimina alguna para subir otra.'}, status=400)
    try:
        procesada = procesar_imagen(archivo, 'CARRUSEL')
    except ImagenInvalida as e:
        return JsonResponse({'message': str(e)}, status=400)

    with transaction.atomic():
        ultimo = TblImagen.objects.select_for_update().aggregate(m=Max('imagen_orden'))['m'] or 0
        TblImagen.objects.create(
            imagen_datos=procesada['datos'], imagen_mime=procesada['mime'],
            imagen_hash=procesada['hash'], imagen_orden=ultimo + 1, imagen_estado=True,
            imagen_enlace=enlace or None, imagen_alt=(request.POST.get('alt') or '').strip()[:120] or None,
        )
    return JsonResponse({'message': 'Imagen agregada al carrusel.'})


@require_POST
@requiere('configuracion')
def imagenes_mover(request, imagen_id):
    """Sube o baja un banner intercambiando su orden con el vecino."""
    imagen = get_object_or_404(TblImagen, pk=imagen_id)
    with transaction.atomic():
        filas = list(TblImagen.objects.select_for_update().only('imagen_id', 'imagen_orden'))
        posicion = next(i for i, fila in enumerate(filas) if fila.pk == imagen.pk)
        vecina = posicion - 1 if request.POST.get('direccion') == 'subir' else posicion + 1
        if 0 <= vecina < len(filas):
            filas[posicion], filas[vecina] = filas[vecina], filas[posicion]
            for orden, fila in enumerate(filas, start=1):
                if fila.imagen_orden != orden:
                    fila.imagen_orden = orden
                    fila.save(update_fields=['imagen_orden'])
    return JsonResponse({'message': 'Orden actualizado.'})


@require_POST
@requiere('configuracion')
def imagenes_estado(request, imagen_id):
    imagen = get_object_or_404(TblImagen.objects.defer('imagen_datos'), pk=imagen_id)
    imagen.imagen_estado = not imagen.imagen_estado
    imagen.save(update_fields=['imagen_estado'])
    return JsonResponse({'message': 'Imagen activada.' if imagen.imagen_estado else 'Imagen oculta del carrusel.'})


@require_POST
@requiere('configuracion')
def imagenes_editar(request, imagen_id):
    imagen = get_object_or_404(TblImagen.objects.defer('imagen_datos'), pk=imagen_id)
    enlace =_enlace_valido(request.POST.get('enlace'))
    if enlace is None:
        return JsonResponse({'message': 'El enlace debe empezar con "/" (página del sitio) o con http:// o https://.'}, status=400)
    imagen.imagen_enlace = enlace or None
    imagen.imagen_alt = (request.POST.get('alt') or '').strip()[:120] or None
    imagen.save(update_fields=['imagen_enlace', 'imagen_alt'])
    return JsonResponse({'message': 'Datos de la imagen guardados.'})


@require_POST
@requiere('configuracion')
def imagenes_eliminar(request, imagen_id):
    imagen = get_object_or_404(TblImagen.objects.defer('imagen_datos'), pk=imagen_id)
    with transaction.atomic():
        imagen.delete()
        _renumerar_carrusel()
    return JsonResponse({'message': 'Imagen eliminada.'})


# ---- Galería de fotos de un producto (Editar artículo): TblProductoImagen con prod_img_principal = 0 ----
@require_POST
@requiere('almacen_editar')
def articulo_galeria_subir(request, producto_id):
    producto = get_object_or_404(TblProducto, pk=producto_id)
    archivos = request.FILES.getlist('imagenes')
    if not archivos:
        return JsonResponse({'message': 'Elige al menos una imagen.'}, status=400)

    guardadas, errores = 0, []
    with transaction.atomic():
        # Se bloquea el producto para que dos subidas a la vez no superen el cupo ni repitan el orden
        TblProducto.objects.select_for_update().get(pk=producto.pk)
        existentes = TblProductoImagen.objects.filter(prod_id=producto.pk, prod_img_principal=False)
        cupo = TblProductoImagen.MAX_GALERIA - existentes.count()
        ultimo = existentes.aggregate(m=Max('prod_img_orden'))['m'] or 0
        for archivo in archivos:
            if guardadas >= cupo:
                errores.append(f'"{archivo.name}": se alcanzó el máximo de {TblProductoImagen.MAX_GALERIA} fotos.')
                continue
            try:
                procesada = procesar_imagen(archivo, 'PRODUCTO')
            except ImagenInvalida as e:
                errores.append(f'"{archivo.name}": {e}')
                continue
            ultimo += 1
            guardadas += 1
            TblProductoImagen.objects.create(
                prod=producto, prod_img_nombre=archivo.name[:255], prod_img_datos=procesada['datos'],
                prod_img_miniatura=procesada['miniatura'], prod_img_mime=procesada['mime'], prod_img_hash=procesada['hash'],
                prod_img_orden=ultimo, prod_img_estado=True, prod_img_principal=False, prod_img_alt=producto.prod_nombre[:120],
            )

    if not guardadas:
        return JsonResponse({'message': ' '.join(errores)}, status=400)
    mensaje = f'{guardadas} foto{"s" if guardadas != 1 else ""} agregada{"s" if guardadas != 1 else ""} a la galería.'
    if errores:
        mensaje += ' No se pudo subir: ' + ' '.join(errores)
    return JsonResponse({'message': mensaje})


@require_POST
@requiere('almacen_editar')
def articulo_galeria_mover(request, imagen_id):
    """Sube o baja una foto de la galería intercambiando su orden con la vecina."""
    foto = get_object_or_404(TblProductoImagen.objects.defer('prod_img_datos', 'prod_img_miniatura'), pk=imagen_id, prod_img_principal=False)
    with transaction.atomic():
        filas = list(TblProductoImagen.objects.select_for_update().filter(prod_id=foto.prod_id, prod_img_principal=False)
                     .only('prod_img_id', 'prod_img_orden'))
        posicion = next(i for i, fila in enumerate(filas) if fila.pk == foto.pk)
        vecina = posicion - 1 if request.POST.get('direccion') == 'subir' else posicion + 1
        if 0 <= vecina < len(filas):
            filas[posicion], filas[vecina] = filas[vecina], filas[posicion]
            for orden, fila in enumerate(filas, start=1):
                if fila.prod_img_orden != orden:
                    fila.prod_img_orden = orden
                    fila.save(update_fields=['prod_img_orden'])
    return JsonResponse({'message': 'Orden actualizado.'})


@require_POST
@requiere('almacen_editar')
def articulo_galeria_eliminar(request, imagen_id):
    foto = get_object_or_404(TblProductoImagen.objects.defer('prod_img_datos', 'prod_img_miniatura'), pk=imagen_id, prod_img_principal=False)
    with transaction.atomic():
        foto.delete()
        _renumerar_galeria(foto.prod_id)
    return JsonResponse({'message': 'Foto eliminada de la galería.'})


#### PROVEEDORES ####
@require_POST
@requiere('compras')
def cambiar_estado_proveedor(request, prov_id):
    proveedor = get_object_or_404(TblProveedor, proveedor_id=prov_id)
    proveedor.proveedor_estado = not proveedor.proveedor_estado
    proveedor.save(update_fields=['proveedor_estado'])

    estado = "activado" if proveedor.proveedor_estado else "desactivado"
    return JsonResponse({"message": f'Proveedor "{proveedor.proveedor_nombre}" ha sido {estado} correctamente.'})

@requiere('compras')
def lista_proveedores(request):
    proveedores = TblProveedor.objects.all()

    context = {
        'breadcrumbs': [['Proveedores', '']],
        'menu_padre': 'compras',
        'menu_hijo': 'proveedores',
        'proveedores': proveedores,
    }

    return render(request, 'tienda/lista_proveedores.html', context)

@requiere('compras')
def verificar_proveedor(request):
    nombre = request.GET.get('nombre')
    ruc = request.GET.get('ruc')
    email = request.GET.get('email')
    telefono = request.GET.get('telefono')

    existeNombre= TblProveedor.objects.filter(proveedor_nombre=nombre).exists() if nombre else False
    existeRuc = TblProveedor.objects.filter(proveedor_ruc=ruc).exists() if ruc else False
    existeEmail = TblProveedor.objects.filter(proveedor_email=email).exists() if email else False
    existeTelefono = TblProveedor.objects.filter(proveedor_telefono=telefono).exists() if telefono else False

    return JsonResponse({'existeEmail': existeEmail, 'existeNombre': existeNombre, 'existeRuc': existeRuc, 'existeTelefono': existeTelefono})

@requiere('compras')
def agregar_proveedor(request):
    if request.method == 'POST':
        form = ProveedorForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                proveedor = form.save()
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': True,
                        'proveedor': {
                            'id': proveedor.proveedor_id,
                            'nombre': proveedor.proveedor_nombre,
                            'ruc': proveedor.proveedor_ruc
                        }
                    })
                else:
                    return redirect('lista_proveedores')
            except Exception as e:
                # Captura cualquier error inesperado al guardar
                print(f'Error al guardar el proveedor: {e}')  # Esto mostrará el error exacto
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'error': 'Ocurrió un error al guardar el proveedor: ' + str(e)
                    })
                else:
                    messages.error(request, f"Ocurrió un error al guardar el proveedor: {str(e)}")
                    context = {
                        'breadcrumbs': [['Proveedores','/lista_proveedores/'],['Registro de nuevo proveedor','']],
                        'menu_padre': 'compras',
                        'menu_hijo': 'proveedores',
                        'form': form,
                    }
                    return render(request, 'tienda/agregar_proveedor.html', context)
        else:
            print('Formulario inválido:', form.errors)
            # Si el formulario es inválido
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                html = render_to_string('tienda/agregar_proveedor_form.html', {'form': form}, request=request)
                return JsonResponse({'success': False, 'html': html})
    else:
        form = ProveedorForm()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('tienda/agregar_proveedor_form.html', {'form': form}, request=request)
            return JsonResponse({'success': False, 'html': html})

    context = {
        'breadcrumbs': [['Proveedores','/lista_proveedores/'],['Registro de nuevo proveedor','']],
        'menu_padre': 'compras',
        'menu_hijo': 'proveedores',
        'form': form,
    }

    return render(request, 'tienda/agregar_proveedor.html', context)

@requiere('compras')
def editar_proveedor(request, prov_id):
    proveedor = get_object_or_404(TblProveedor, proveedor_id = prov_id)
    if request.method == 'POST':
        form = ProveedorForm(request.POST, instance=proveedor)

        if form.is_valid():
            proveedor.save()
            return redirect('lista_proveedores')
            
        else:
            print(form.errors)
    else:
        form = ProveedorForm(instance=proveedor)

    # En edición no hay autocompletado: los datos de SUNAT se pueden corregir a mano
    for campo in form.fields.values():
        campo.widget.attrs.pop('readonly', None)

    context = {
        'breadcrumbs': [['Proveedores','/lista_proveedores/'],['Edición de proveedor','']],
        'menu_padre': 'compras',
        'menu_hijo': 'proveedores',
        'form': form,
        'proveedor': proveedor,
    }

    return render(request, 'tienda/editar_proveedor.html', context)

@requiere('compras')
def detalle_proveedor(request, prov_id):
    proveedor = get_object_or_404(TblProveedor, pk=prov_id)

    # Historial de compras a este proveedor (las anuladas se listan, pero no suman en los totales)
    compras = (TblEntrada.objects.filter(proveedor=proveedor)
               .select_related('tipo_doc_almacen').order_by('-entrada_fecha', '-entrada_id'))
    vigentes = compras.filter(entrada_anulada=False)
    resumen = vigentes.aggregate(cantidad=Count('entrada_id'), total=Sum('entrada_costo_total'), ultima=Max('entrada_fecha'))

    context = {
        'breadcrumbs': [['Proveedores','/lista_proveedores/'],['Detalle de proveedor','']],
        'menu_padre': 'compras',
        'menu_hijo': 'proveedores',
        'proveedor': proveedor,
        'compras': compras,
        'resumen_compras': resumen,
    }

    return render(request, 'tienda/detalle_proveedor.html', context)

#### INGRESOS ####
@requiere('compras')
def lista_ingresos(request):
    ingresos = TblEntrada.objects.select_related(
        'proveedor', 'tipo_doc_almacen', 'usuario'
    ).all()

    context = {
        'breadcrumbs': [['Compras', '']],
        'menu_padre': 'compras',
        'menu_hijo': 'ingresos',
        'ingresos': ingresos,
    }

    return render(request, 'tienda/lista_ingresos.html', context)

@requiere('compras')
def validar_serie(request):
    try:
        serie = request.GET.get('serie', '').strip()
        existe = TblProductoSerie.objects.filter(prod_ser_nro_chasis=serie).exists()
        return JsonResponse({'existe': existe})
    except Exception as e:
        print(f'Error al consultar serie: {e}')

# VIN: 17 caracteres alfanuméricos, sin I, O ni Q. N° motor: hasta 20 alfanuméricos.
# Solo las motos llevan serie (los accesorios entran por cantidad).
REGEX_VIN = re.compile(r'^[A-HJ-NPR-Z0-9]{17}$')
REGEX_NRO_MOTOR = re.compile(r'^[A-Z0-9]{1,20}$')

def calcular_costo_neto(precio_con_igv, serv_log_con_igv, tasa, acond, igv_pct=Decimal('18')):
    """Costo neto por unidad (sin IGV) de un producto de entrada.

    costo_neto = precio sin IGV + serv. logisticos sin IGV + tasas + acondicionamiento
    """
    dos = Decimal('0.01')
    factor = 1 + igv_pct / 100
    precio_sin_igv = (Decimal(precio_con_igv) / factor).quantize(dos)
    serv_log_sin_igv = (Decimal(serv_log_con_igv) / factor).quantize(dos)
    gastos_sin_igv = serv_log_sin_igv + Decimal(tasa) + Decimal(acond)
    return {
        'precio_sin_igv': precio_sin_igv,
        'serv_log_sin_igv': serv_log_sin_igv,
        'gastos_sin_igv': gastos_sin_igv,
        'costo_neto': precio_sin_igv + gastos_sin_igv,
    }


# Controles al registrar una compra (alertas contra errores de digitación)
TOLERANCIA_TOTAL_DOC = Decimal('0.10')   # S/ de diferencia permitida entre el total de la factura y el calculado
UMBRAL_GASTO_ADICIONAL = Decimal('20')   # % de variación (sube o baja) de los gastos adicionales frente al último ingreso que dispara alerta


def _documento_duplicado(proveedor_id, tipo_doc_id, num_doc, excluir_id=None):
    """Compra ya registrada con el mismo proveedor + tipo + N° de documento (None si no existe)."""
    if not (proveedor_id and tipo_doc_id and num_doc):
        return None
    qs = TblEntrada.objects.filter(
        proveedor_id=proveedor_id, tipo_doc_almacen_id=tipo_doc_id, entrada_num_doc=num_doc, entrada_anulada=False,
    )
    if excluir_id:
        qs = qs.exclude(pk=excluir_id)
    return qs.first()


def _referencias_costo():
    """Gastos adicionales (sin IGV) por unidad del último ingreso no anulado de cada producto, para la alerta de la compra."""
    ref = {}
    for d in TblDetEntrada.objects.filter(entrada__entrada_anulada=False).order_by('-det_entrada_id').values(
            'prod_id', 'det_entrada_serv_log_not_sin_igv', 'det_entrada_tasa_dere_esta', 'det_entrada_acond'):
        if d['prod_id'] not in ref:
            ref[d['prod_id']] = {'ultimo_gasto': float(
                (d['det_entrada_serv_log_not_sin_igv'] or 0) + (d['det_entrada_tasa_dere_esta'] or 0) + (d['det_entrada_acond'] or 0)
            )}
    return ref


def _alertas_compra(articulos, igv_pct):
    """Alerta suave de una compra: gastos adicionales que suben o bajan más del umbral frente al último ingreso.
    Devuelve una lista de textos (vacía si nada llama la atención)."""
    ref = _referencias_costo()
    alertas = []
    for art in articulos:
        producto = TblProducto.objects.filter(pk=art["id"]).first()
        r = ref.get(art["id"])
        if producto is None or not r:
            continue
        ultimo_gasto = Decimal(str(r['ultimo_gasto']))
        if ultimo_gasto <= 0:
            continue
        costos = calcular_costo_neto(
            Decimal(str(art["precio"])), Decimal(str(art.get("serv_log_con_igv") or 0)),
            Decimal(str(art.get("tasa") or 0)), Decimal(str(art.get("acond") or 0)), igv_pct,
        )
        var_gasto = (costos['gastos_sin_igv'] - ultimo_gasto) / ultimo_gasto * 100
        if abs(var_gasto) > UMBRAL_GASTO_ADICIONAL:
            alertas.append(f"{producto.prod_nombre}: gastos adicionales S/ {costos['gastos_sin_igv']:.2f}, {var_gasto:+.0f}% frente al último (S/ {ultimo_gasto:.2f}).")
    return alertas


@transaction.atomic
@requiere('compras')
def agregar_ingresos(request):
    if request.method == "POST":
        try:
            proveedor_id = request.POST.get("proveedor_id")
            tipo_doc_id = request.POST.get("tipo_doc")
            entrada_num_doc = request.POST.get("entrada_num_doc")
            #entrada_fecha = request.POST.get("entrada_fecha")
            entrada_igv = float(request.POST.get("entrada_igv", 0))
            entrada_subtotal = float(request.POST.get("subtotal_entrada") or 0)
            entrada_monto_igv = float(request.POST.get("montoIgv_entrada") or 0)
            entrada_total = float(request.POST.get("total_entrada") or 0)

            articulos_json = request.POST.get("articulos")  # Este es un JSON con los productos
            articulos = json.loads(articulos_json)

            fch_act = timezone.now()

            if not articulos:
                messages.error(request, "Debe agregar al menos un producto.")
                return redirect("agregar_ingresos")

            # Controles contra errores de registro (se repiten aquí: el navegador no es de fiar)
            try:
                total_documento = Decimal(str(request.POST.get("total_documento") or ""))
            except Exception:
                total_documento = None
            if total_documento is None:
                messages.error(request, "Ingrese el total del documento (según la factura).")
                return redirect("agregar_ingresos")
            if abs(total_documento - Decimal(str(entrada_total))) > TOLERANCIA_TOTAL_DOC:
                messages.error(request, f"El total del documento (S/ {total_documento:.2f}) no cuadra con el total calculado (S/ {entrada_total:.2f}). Revisa precios, cantidades y el modo con/sin IGV.")
                return redirect("agregar_ingresos")
            duplicada = _documento_duplicado(proveedor_id, tipo_doc_id, (entrada_num_doc or "").strip())
            if duplicada:
                messages.error(request, f"Ese proveedor ya tiene registrado el documento '{entrada_num_doc}' (compra N° {duplicada.entrada_id}).")
                return redirect("agregar_ingresos")
            alertas = _alertas_compra(articulos, Decimal(str(entrada_igv)))
            if alertas and request.POST.get("alertas_confirmadas") != "1":
                messages.error(request, "Hay alertas sin confirmar:\n" + "\n".join(alertas))
                return redirect("agregar_ingresos")


            # Guardar entrada
            entrada = TblEntrada.objects.create(
                entrada_fecha=fch_act,  #fch actual,
                entrada_num_doc=entrada_num_doc,
                entrada_subtotal=entrada_subtotal,
                entrada_costo_igv=entrada_monto_igv,
                entrada_igv=entrada_igv,
                entrada_precio_con_igv=request.POST.get("precio_con_igv") == "1",
                entrada_costo_total=entrada_total,
                proveedor_id=proveedor_id,
                tipo_doc_almacen_id=tipo_doc_id,
                usuario_id=request.user.id
            )

            def error_series(mensaje):
                # La entrada ya se creó arriba: se revierte para no dejarla huérfana.
                transaction.set_rollback(True)
                messages.error(request, mensaje)
                return redirect("agregar_ingresos")

            chasis_vistos = set()

            # Guardar detalle por producto
            for art in articulos:
                if art["cantidad"] <= 0 or art["precio"] <= 0:
                    messages.error(request, "Cantidad y precio deben ser mayores a cero.")
                    return redirect("agregar_ingresos")
                
                # El grupo se toma de la BD, no del cliente.
                #  - Motos: por unidad N° chasis (VIN) + N° motor + color (variante).
                #  - Accesorios: SIN series; si tienen variantes (color/talla), la cantidad se reparte entre ellas.
                producto = TblProducto.objects.filter(pk=art["id"]).first()
                if producto is None:
                    return error_series(f"El producto {art['id']} no existe.")
                nombre_prod = producto.prod_nombre
                es_moto = producto.prod_grupo == 'MOTOCICLETA'
                variantes_activas = {v.pk: v for v in TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)}

                chasis_lista, motor_lista, color_lista = [], [], []
                unidades_por_variante = {}  # variante_id -> unidades que llegan en esta entrada

                if es_moto:
                    if not variantes_activas:
                        return error_series(f"La motocicleta {nombre_prod} no tiene colores definidos: agrégalos en Editar producto antes de registrar la entrada.")
                    chasis_lista = [s.strip().upper() for s in request.POST.getlist(f'chasis_{art["id"]}[]')]
                    motor_lista = [s.strip().upper() for s in request.POST.getlist(f'motor_{art["id"]}[]')]
                    color_lista = [s.strip() for s in request.POST.getlist(f'color_{art["id"]}[]')]
                    if not (len(chasis_lista) == len(motor_lista) == len(color_lista) == art["cantidad"]):
                        return error_series(f"Debe ingresar el N° de chasis, el N° de motor y el color de cada una de las {art['cantidad']} unidades de {nombre_prod}.")
                    for chasis, motor, color in zip(chasis_lista, motor_lista, color_lista):
                        if not REGEX_VIN.match(chasis):
                            return error_series(f"El N° de chasis '{chasis}' de {nombre_prod} no es válido: deben ser 17 caracteres alfanuméricos, sin las letras I, O ni Q.")
                        if not REGEX_NRO_MOTOR.match(motor):
                            return error_series(f"El N° de motor '{motor}' de {nombre_prod} no es válido: use hasta 20 caracteres alfanuméricos.")
                        if not color.isdigit() or int(color) not in variantes_activas:
                            return error_series(f"Elige un color válido para el chasis '{chasis}' de {nombre_prod}.")
                        unidades_por_variante[int(color)] = unidades_por_variante.get(int(color), 0) + 1

                    # N° de chasis único: no repetido en el formulario ni en la BD
                    for chasis in chasis_lista:
                        if chasis in chasis_vistos:
                            return error_series(f"El N° de chasis '{chasis}' está repetido en el formulario.")
                        chasis_vistos.add(chasis)
                        if TblProductoSerie.objects.filter(prod_ser_nro_chasis=chasis).exists():
                            return error_series(f"El N° de chasis '{chasis}' ya existe.")
                elif variantes_activas:
                    for var_id in variantes_activas:
                        texto = (request.POST.get(f'var_{art["id"]}_{var_id}') or '0').strip()
                        if not texto.isdigit():
                            return error_series(f"La cantidad de la variante {variantes_activas[var_id].prod_var_codigo} de {nombre_prod} no es válida.")
                        if int(texto) > 0:
                            unidades_por_variante[var_id] = int(texto)
                    if sum(unidades_por_variante.values()) != art["cantidad"]:
                        return error_series(f"La suma de las cantidades por variante de {nombre_prod} ({sum(unidades_por_variante.values())}) no coincide con la cantidad de la línea ({art['cantidad']}).")

                # Gastos adicionales por unidad (el sin IGV lo calcula el servidor)
                serv_log_con_igv = Decimal(str(art.get("serv_log_con_igv") or 0))
                tasa = Decimal(str(art.get("tasa") or 0))
                acond = Decimal(str(art.get("acond") or 0))
                if serv_log_con_igv < 0 or tasa < 0 or acond < 0:
                    messages.error(request, "Los gastos adicionales no pueden ser negativos.")
                    return redirect("agregar_ingresos")
                costos = calcular_costo_neto(
                    Decimal(str(art["precio"])), serv_log_con_igv, tasa, acond,
                    Decimal(str(entrada_igv)),
                )

                detEntrada = TblDetEntrada.objects.create(
                    entrada=entrada,
                    prod_id=art["id"],
                    det_entrada_cantidad=art["cantidad"],
                    det_entrada_precio_costo=art["precio"],
                    det_entrada_sub_total=art["subtotal"],
                    det_entrada_serv_log_not_con_igv=serv_log_con_igv,
                    det_entrada_serv_log_not_sin_igv=costos['serv_log_sin_igv'],
                    det_entrada_tasa_dere_esta=tasa,
                    det_entrada_acond=acond,
                )

                # Motos: una serie por unidad, con su color
                for chasis, motor, color in zip(chasis_lista, motor_lista, color_lista):
                    TblProductoSerie.objects.create(
                        prod_ser_nro_chasis=chasis,
                        prod_ser_nro_motor=motor,
                        prod_var_id=int(color),
                        prod_ser_estado=1,
                        prod_ser_fecha_sit=fch_act,
                        det_entrada=detEntrada
                    )

                # Desglose por variante y contador de stock de cada una (el kardex recibe el total abajo)
                for var_id, unidades in unidades_por_variante.items():
                    TblDetEntradaVariante.objects.create(det_entrada=detEntrada, prod_var_id=var_id, cantidad=unidades)
                    mover_variante('ENTRADA', var_id, unidades)

                # Llamar al procedimiento almacenado
                with connection.cursor() as cursor:
                    cursor.callproc("sp_actualizar_kardex", [
                        'ENTRADA',
                        art["id"],
                        art["cantidad"],
                        costos['costo_neto'],  # costo neto x und (sin IGV)
                        0  # cantidad_salida
                    ])
                aplicar_redondeo_kardex(art["id"])

            messages.success(request, "Entrada registrada correctamente.")
            return redirect("lista_ingresos")  # Puedes cambiar a la vista de listado

        except Exception as e:
            # Marcar rollback si ocurre error
            transaction.set_rollback(True)

            # Extraer mensaje SQL si viene de procedimiento
            mensaje_mysql = str(e)
            if hasattr(e, 'args') and len(e.args) > 1:
                mensaje_mysql = e.args[1]

            messages.error(request, f"Ocurrió un error: {mensaje_mysql}")
            return redirect("agregar_ingresos")

    proveedores = TblProveedor.objects.filter(proveedor_estado=True)
    tipos_doc = TblTipoDocAlmacen.objects.filter(tipo_doc_almacen_tipo__in=['ES', 'E', 'EI'])
    productos = TblProducto.objects.filter(prod_estado=True).select_related('tblkardex')

    numero_documento = request.GET.get('num_doc')

    if numero_documento:
        # Duplicado por proveedor + tipo + N° (sin proveedor o tipo elegido todavía no hay nada que comparar)
        duplicada = _documento_duplicado(request.GET.get('proveedor_id'), request.GET.get('tipo_doc'), numero_documento.strip())
        return JsonResponse({'existeNumDoc': duplicada is not None, 'compra_id': duplicada.entrada_id if duplicada else None})


    # Variantes activas de cada producto, para el selector de color (motos) y la cantidad por variante (accesorios)
    variantes_por_producto = {}
    for v in TblProductoVariante.objects.filter(prod_var_estado=True).order_by('prod_var_color', 'prod_var_id'):
        variantes_por_producto.setdefault(v.prod_id, []).append({
            'id': v.prod_var_id, 'color': v.prod_var_color, 'talla': v.prod_var_talla, 'codigo': v.prod_var_codigo,
        })
    for lista in variantes_por_producto.values():
        lista.sort(key=lambda x: (x['color'], orden_talla(x['talla'])))

    context = {
        'breadcrumbs': [['Compras','/lista_ingresos/'],['Registro de nueva compra','']],
        'menu_padre': 'compras',
        'menu_hijo': 'ingresos',
        'proveedores': proveedores,
        'tipos_doc': tipos_doc,
        'productos': productos,
        'variantes_por_producto': variantes_por_producto,
        'referencias_costo': {
            'productos': _referencias_costo(),
            'umbral_gasto': float(UMBRAL_GASTO_ADICIONAL),
            'tolerancia_total': float(TOLERANCIA_TOTAL_DOC),
        },
    }

    return render(request, 'tienda/agregar_ingresos.html', context)

def _datos_detalle_ingreso(entrada):
    """Líneas de la compra con sus series, variantes y costos calculados, y el resumen de costo real
    (lo comparten el detalle y la edición)."""
    detalles = list(TblDetEntrada.objects.filter(entrada=entrada).select_related('prod'))

    # Series de las motos (chasis / motor / color) y cantidad por variante de los accesorios, por línea
    series_por_linea, variantes_por_linea = {}, {}
    for s in TblProductoSerie.objects.filter(det_entrada__in=detalles).select_related('prod_var').order_by('prod_ser_id'):
        series_por_linea.setdefault(s.det_entrada_id, []).append(s)
    for v in TblDetEntradaVariante.objects.filter(det_entrada__in=detalles).select_related('prod_var').order_by('prod_var__prod_var_color', 'prod_var__prod_var_talla'):
        variantes_por_linea.setdefault(v.det_entrada_id, []).append(v)

    igv_pct = Decimal(str(entrada.entrada_igv or 18))
    valor_compra = gastos_con_igv = tasas_gastos = serv_log_igv = Decimal('0')
    for d in detalles:
        c = calcular_costo_neto(
            d.det_entrada_precio_costo, d.det_entrada_serv_log_not_con_igv,
            d.det_entrada_tasa_dere_esta, d.det_entrada_acond, igv_pct,
        )
        d.gastos_total = d.det_entrada_serv_log_not_con_igv + d.det_entrada_tasa_dere_esta + d.det_entrada_acond
        d.costo_neto = c['costo_neto']
        d.precio_sin_igv = c['precio_sin_igv']
        d.gastos_sin_igv = c['gastos_sin_igv']
        d.igv_gasto = d.det_entrada_serv_log_not_con_igv - c['serv_log_sin_igv']
        d.total_sin_igv = c['precio_sin_igv'] * d.det_entrada_cantidad
        d.total_con_igv = d.det_entrada_precio_costo * d.det_entrada_cantidad  # precio digitado con IGV × cantidad
        d.series = series_por_linea.get(d.det_entrada_id, [])
        d.variantes = variantes_por_linea.get(d.det_entrada_id, [])
        cant = d.det_entrada_cantidad
        valor_compra += c['precio_sin_igv'] * cant
        gastos_con_igv += c['serv_log_sin_igv'] * cant
        tasas_gastos += (d.det_entrada_tasa_dere_esta + d.det_entrada_acond) * cant
        serv_log_igv += d.igv_gasto * cant
    resumen = {
        'valor_compra': valor_compra,
        'gastos_con_igv': gastos_con_igv,
        'tasas_gastos': tasas_gastos,
        'costo_neto_real': valor_compra + gastos_con_igv + tasas_gastos,
        'igv_gastos': serv_log_igv,
        'igv_recuperable': entrada.entrada_costo_igv + serv_log_igv,
    }
    return detalles, resumen


@transaction.atomic
@requiere('compras')
def editar_ingreso(request, ingreso_id):
    """Edita los datos del documento (proveedor, tipo y N°) y el N° de chasis / motor de las motos aún sin vender.

    Cantidades, precios, gastos y colores NO se editan: el kardex y el stock por variante se derivan de ellos
    (sp_actualizar_kardex promedia el costo), así que cambiarlos exigiría revertir y rehacer la compra."""
    entrada = get_object_or_404(TblEntrada, pk=ingreso_id)
    if entrada.entrada_anulada:
        messages.error(request, f"La compra N° {entrada.entrada_id} está anulada: ya no se puede editar.")
        return redirect("detalle_ingreso", ingreso_id=ingreso_id)

    if request.method == "POST":
        try:
            proveedor_id = request.POST.get("proveedor_id")
            tipo_doc_id = request.POST.get("tipo_doc")
            num_doc = (request.POST.get("entrada_num_doc") or "").strip()

            def error(mensaje):
                transaction.set_rollback(True)
                messages.error(request, mensaje)
                return redirect("editar_ingreso", ingreso_id=ingreso_id)

            if not (proveedor_id and tipo_doc_id and num_doc):
                return error("Proveedor, tipo y N° de documento son obligatorios.")
            if not TblProveedor.objects.filter(pk=proveedor_id).exists():
                return error("El proveedor elegido no existe.")
            if not TblTipoDocAlmacen.objects.filter(pk=tipo_doc_id).exists():
                return error("El tipo de documento elegido no existe.")
            otra = _documento_duplicado(proveedor_id, tipo_doc_id, num_doc, excluir_id=ingreso_id)
            if otra:
                return error(f"Ese proveedor ya tiene registrado el documento '{num_doc}' (compra N° {otra.entrada_id}).")

            entrada.proveedor_id = proveedor_id
            entrada.tipo_doc_almacen_id = tipo_doc_id
            entrada.entrada_num_doc = num_doc
            entrada.save(update_fields=['proveedor', 'tipo_doc_almacen', 'entrada_num_doc'])

            # Series editables: solo las que siguen en almacén (sin salida ni venta)
            series = TblProductoSerie.objects.filter(
                det_entrada__entrada=entrada, det_salida__isnull=True, prod_ser_estado=1,
            ).select_related('det_entrada__prod')
            chasis_vistos = set()
            for s in series:
                chasis = (request.POST.get(f'chasis_{s.pk}') or '').strip().upper()
                motor = (request.POST.get(f'motor_{s.pk}') or '').strip().upper()
                nombre = s.det_entrada.prod.prod_nombre
                if s.det_entrada.prod.prod_grupo != 'MOTOCICLETA':
                    continue
                if not REGEX_VIN.match(chasis):
                    return error(f"El N° de chasis '{chasis}' de {nombre} no es válido: deben ser 17 caracteres alfanuméricos, sin las letras I, O ni Q.")
                if not REGEX_NRO_MOTOR.match(motor):
                    return error(f"El N° de motor '{motor}' de {nombre} no es válido: use hasta 20 caracteres alfanuméricos.")
                if chasis in chasis_vistos:
                    return error(f"El N° de chasis '{chasis}' está repetido en el formulario.")
                chasis_vistos.add(chasis)
                if TblProductoSerie.objects.filter(prod_ser_nro_chasis=chasis).exclude(pk=s.pk).exists():
                    return error(f"El N° de chasis '{chasis}' ya existe en otra unidad.")
                if (s.prod_ser_nro_chasis, s.prod_ser_nro_motor) != (chasis, motor):
                    s.prod_ser_nro_chasis = chasis
                    s.prod_ser_nro_motor = motor
                    s.save(update_fields=['prod_ser_nro_chasis', 'prod_ser_nro_motor'])

            messages.success(request, "Compra actualizada correctamente.")
            return redirect("detalle_ingreso", ingreso_id=ingreso_id)
        except Exception as e:
            transaction.set_rollback(True)
            print(traceback.format_exc())
            messages.error(request, f"Ocurrió un error: {e}")
            return redirect("editar_ingreso", ingreso_id=ingreso_id)

    detalles, resumen = _datos_detalle_ingreso(entrada)
    context = {
        'resumen': resumen,
        'breadcrumbs': [['Compras', '/lista_ingresos/'], ['Editar compra', '']],
        'menu_padre': 'compras',
        'menu_hijo': 'ingresos',
        'entrada': entrada,
        'detalles': detalles,
        'proveedores': TblProveedor.objects.filter(Q(proveedor_estado=True) | Q(pk=entrada.proveedor_id)),
        'tipos_doc': TblTipoDocAlmacen.objects.filter(Q(tipo_doc_almacen_tipo__in=['ES', 'E', 'EI']) | Q(pk=entrada.tipo_doc_almacen_id)),
    }
    return render(request, 'tienda/editar_ingreso.html', context)


@requiere('compras')
def detalle_ingreso(request, ingreso_id):
    try:
        entrada = get_object_or_404(TblEntrada, pk=ingreso_id)
        detalles, resumen = _datos_detalle_ingreso(entrada)

        context = {
            'resumen': resumen,
            'breadcrumbs': [['Compras','/lista_ingresos/'],['Detalle de compra','']],
            'menu_padre': 'compras',
            'menu_hijo': 'ingresos',
            'entrada': entrada,
            'detalles': detalles,
        }
        return render(request, 'tienda/detalle_ingreso.html', context)
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error en vista detalle_ingreso:")
        print(traceback.format_exc())
        messages.error(request, f"Ocurrió un error: {str(e)}")
        return redirect("lista_ingresos")


def _compras_vigentes_previas(entrada, prod):
    """Líneas de compras no anuladas del producto anteriores a `entrada` (la más reciente primero)."""
    return TblDetEntrada.objects.filter(prod=prod, entrada__entrada_anulada=False).exclude(entrada=entrada).filter(
        Q(entrada__entrada_fecha__lt=entrada.entrada_fecha)
        | Q(entrada__entrada_fecha=entrada.entrada_fecha, entrada__entrada_id__lt=entrada.entrada_id)
    ).select_related('entrada').order_by('-entrada__entrada_fecha', '-entrada__entrada_id', '-det_entrada_id')


def _bloqueos_anulacion(entrada):
    """Motivos por los que NO se puede anular la compra (lista vacía = se puede).

    Solo se anula si es el último movimiento de cada producto que contiene: así el kardex vuelve exactamente al estado previo.
    Con compras o ventas/salidas posteriores habría que ajustar costos (no está cubierto)."""
    if entrada.entrada_anulada:
        return [f"La compra N° {entrada.entrada_id} ya está anulada."]
    bloqueos = []
    for det in TblDetEntrada.objects.filter(entrada=entrada).select_related('prod'):
        nombre = det.prod.prod_nombre
        posteriores = TblDetEntrada.objects.filter(prod=det.prod, entrada__entrada_anulada=False).exclude(entrada=entrada).filter(
            Q(entrada__entrada_fecha__gt=entrada.entrada_fecha)
            | Q(entrada__entrada_fecha=entrada.entrada_fecha, entrada__entrada_id__gt=entrada.entrada_id)
        ).values_list('entrada_id', flat=True).distinct()
        if posteriores:
            bloqueos.append(f"{nombre}: ya hay una compra posterior (N° {', '.join(str(p) for p in sorted(posteriores))}).")
        ventas = TblDetVenta.objects.filter(
            prod=det.prod, venta__venta_eliminado=False, venta__venta_fecha_venta__gt=entrada.entrada_fecha,
        ).count()
        if ventas:
            bloqueos.append(f"{nombre}: tiene {ventas} línea(s) de venta posteriores a la compra.")
        salidas = TblDetSalida.objects.filter(
            prod=det.prod, salida__salida_eliminado=False, salida__salida_fecha__gt=entrada.entrada_fecha,
        ).count()
        if salidas:
            bloqueos.append(f"{nombre}: tiene {salidas} línea(s) de salida posteriores a la compra.")
        if TblProductoSerie.objects.filter(det_entrada=det).exclude(prod_ser_estado=1, det_salida__isnull=True).exists():
            bloqueos.append(f"{nombre}: alguna unidad de esta compra ya no está en almacén.")
        kardex = TblKardex.objects.filter(prod=det.prod).first()
        if kardex is None or kardex.kardex_stock_actual < det.det_entrada_cantidad:
            bloqueos.append(f"{nombre}: el stock actual no alcanza para revertir las {det.det_entrada_cantidad} unidades.")
        for dv in TblDetEntradaVariante.objects.filter(det_entrada=det).select_related('prod_var'):
            if dv.prod_var.prod_var_stock < dv.cantidad:
                bloqueos.append(f"{nombre}: la variante {dv.prod_var.prod_var_codigo} tiene menos stock ({dv.prod_var.prod_var_stock}) que lo ingresado ({dv.cantidad}).")
    return bloqueos


@transaction.atomic
@requiere('compras')
def anular_ingreso(request, ingreso_id):
    """Anula la compra: revierte kardex y stock por variante, elimina las series (liberan el N° de chasis) y la deja marcada."""
    if request.method != "POST":
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    entrada = get_object_or_404(TblEntrada.objects.select_for_update(), pk=ingreso_id)
    motivo = (request.POST.get("motivo") or "").strip()
    if len(motivo) < 5:
        return JsonResponse({'ok': False, 'mensaje': 'Escribe el motivo de la anulación (mínimo 5 caracteres).'}, status=400)
    if len(motivo) > 200:
        return JsonResponse({'ok': False, 'mensaje': 'El motivo no puede pasar de 200 caracteres.'}, status=400)

    bloqueos = _bloqueos_anulacion(entrada)
    if bloqueos:
        return JsonResponse({'ok': False, 'mensaje': 'No se puede anular esta compra.', 'bloqueos': bloqueos}, status=409)

    try:
        for det in TblDetEntrada.objects.filter(entrada=entrada).select_related('prod'):
            costo = calcular_costo_neto(
                det.det_entrada_precio_costo, det.det_entrada_serv_log_not_con_igv,
                det.det_entrada_tasa_dere_esta, det.det_entrada_acond, entrada.entrada_igv,
            )['costo_neto']
            anterior = _compras_vigentes_previas(entrada, det.prod).first()
            if anterior:
                ult_precio = calcular_costo_neto(
                    anterior.det_entrada_precio_costo, anterior.det_entrada_serv_log_not_con_igv,
                    anterior.det_entrada_tasa_dere_esta, anterior.det_entrada_acond, anterior.entrada.entrada_igv,
                )['costo_neto']
                ult_cant = anterior.det_entrada_cantidad
            else:
                ult_precio, ult_cant = Decimal('0'), 0

            for dv in TblDetEntradaVariante.objects.filter(det_entrada=det):
                mover_variante('SALIDA', dv.prod_var_id, dv.cantidad)
            TblProductoSerie.objects.filter(det_entrada=det).delete()
            with connection.cursor() as cursor:
                cursor.callproc("sp_revertir_entrada", [det.prod_id, det.det_entrada_cantidad, costo, ult_precio, ult_cant])
            aplicar_redondeo_kardex(det.prod_id)

        entrada.entrada_anulada = True
        entrada.entrada_anulada_fecha = timezone.now()
        entrada.entrada_anulada_usuario = request.user
        entrada.entrada_anulada_motivo = motivo
        entrada.save(update_fields=['entrada_anulada', 'entrada_anulada_fecha', 'entrada_anulada_usuario', 'entrada_anulada_motivo'])
    except Exception as e:
        transaction.set_rollback(True)
        print(traceback.format_exc())
        mensaje_mysql = e.args[1] if len(getattr(e, 'args', ())) > 1 else str(e)
        return JsonResponse({'ok': False, 'mensaje': f'Ocurrió un error: {mensaje_mysql}'}, status=500)

    messages.success(request, f"Compra N° {entrada.entrada_id} anulada. El kardex y el stock volvieron al estado previo.")
    return JsonResponse({'ok': True, 'mensaje': 'Compra anulada.'})

#### CLIENTES ####
@requiere('ventas')
def lista_clientes(request):
    clientes = TblCliente.objects.all()

    context = {
        'breadcrumbs': [['Clientes', '']],
        'menu_padre': 'ventas',
        'menu_hijo': 'clientes',
        'clientes': clientes,
    }

    return render(request, 'tienda/lista_clientes.html', context)

@requiere('ventas')
def verificar_datos_cliente(request):
    numDocClie = request.GET.get('numDocClien')
    emailClie = request.GET.get('emailClien')
    telefClie = request.GET.get('telefo')
    existeDocClie = TblCliente.objects.filter(cliente_nrodocumento=numDocClie).exists() if numDocClie else False
    existeEmailClie = TblCliente.objects.filter(cliente_email=emailClie).exists() if emailClie else False
    existeTelefClie = TblCliente.objects.filter(cliente_telefono=telefClie).exists() if telefClie else False

    return JsonResponse({'existeDocCliente': existeDocClie, 'existsEmailCliente': existeEmailClie, 'existsTelefCliente': existeTelefClie})

def generar_contrasena(longitud=8):
    return ''.join(random.choices(string.ascii_letters + string.digits, k=longitud))

@requiere('ventas')
def agregar_cliente(request):
    if request.method == 'POST':
        form = ClienteForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                # Obtener datos del formulario
                data = form.cleaned_data
                tipo_documento = data['cliente_tipodocumento']
                documento = data['cliente_nrodocumento']
                nombre = data['cliente_nombre']
                paterno = data['cliente_paterno']
                materno = data['cliente_materno']
                nacimiento = data['cliente_fechanac']
                telefono = data['cliente_telefono']
                correo = data['cliente_email']
                sexo = data['cliente_sexo']
                direccion = data['cliente_direccion']

                # Generar contraseña
                contrasena = generar_contrasena()

                # Obtener tipo de usuario y cargo predeterminado
                tipo_cliente = TblTipoUsuario.objects.get(tipo_usuario_descrip__iexact='cliente')
                cargo_nulo = TblCargo.objects.get(cargo_emp_descrip__iexact='Sin_cargo')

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
                cliente = TblCliente.objects.create(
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
                send_mail_api(
                    subject='Bienvenido a Nexus Motos',
                    message=f'Hola {nombre}, ya eres parte de nuestros clientes. Tu usuario es: {documento} y tu contraseña: {contrasena}',
                    recipient_list=[correo],
                )

                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': True,
                        'cliente': {
                            'id': cliente.cliente_id,
                            'nombre': f"{cliente.cliente_nombre} {cliente.cliente_paterno}",
                            'documento': cliente.cliente_nrodocumento,
                        }
                    })
                else:
                    return redirect('lista_clientes')
            except Exception as e:
                # Captura cualquier error inesperado al guardar
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'error': 'Ocurrió un error al guardar el cliente: ' + str(e)
                    })
                else:
                    messages.error(request, f"Ocurrió un error al guardar el cliente: {str(e)}")
                    context = {
                        'breadcrumbs': [['Clientes','/lista_clientes/'],['Registro de nuevo cliente','']],
                        'menu_padre': 'ventas',
                        'menu_hijo': 'clientes',
                        'form': form,
                    }
                    return render(request, 'tienda/agregar_cliente.html', context)
        else:
            # Si el formulario es inválido
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                html = render_to_string('tienda/agregar_cliente_form.html', {'form': form}, request=request)
                return JsonResponse({'success': False, 'html': html})
    else:
        form = ClienteForm()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('tienda/agregar_cliente_form.html', {'form': form}, request=request)
            return JsonResponse({'success': False, 'html': html})
    
    context = {
        'breadcrumbs': [['Clientes','/lista_clientes/'],['Registro de nuevo cliente','']],
        'menu_padre': 'ventas',
        'menu_hijo': 'clientes',
        'form': form,
    }

    return render(request, 'tienda/agregar_cliente.html', context)

@requiere('ventas')
def editar_cliente(request, clien_id):
    cliente = get_object_or_404(TblCliente, cliente_id = clien_id)
    # Se abre desde Clientes (Ventas) o desde la pestaña Clientes de Configuración → Usuarios (?origen=usuarios):
    # solo cambian la navegación y a dónde se vuelve; el formulario es el mismo
    desde_usuarios = request.GET.get('origen') == 'usuarios'
    volver = 'lista_usuarios' if desde_usuarios else 'lista_clientes'

    if request.method == 'POST':
        form = ClienteForm(request.POST, instance=cliente)

        if form.is_valid():
            with transaction.atomic():
                cliente = form.save()
                _sincronizar_usuario_cliente(cliente)
            return redirect(volver)

        else:
            print(form.errors)
    else:
        form = ClienteForm(instance=cliente)

    context = {
        'breadcrumbs': [['Usuarios','/lista_usuarios/'],['Edición de cliente','']] if desde_usuarios
                       else [['Clientes','/lista_clientes/'],['Edición de cliente','']],
        'menu_padre': 'accesos' if desde_usuarios else 'ventas',
        'menu_hijo': 'usuarios' if desde_usuarios else 'clientes',
        'form': form,
        'cliente': cliente,
        'volver_url': reverse(volver),
    }
    return render(request, 'tienda/editar_cliente.html', context)


def _sincronizar_usuario_cliente(cliente):
    """Copia a la cuenta de acceso (TblUsuario) los datos que se editaron en el cliente: la lista de Usuarios y la recuperación
    de la cuenta (`recuperar_cuenta` busca por usuario_email) leen esos campos. El documento no se toca: es el usuario de acceso."""
    usuario = cliente.usuario
    if usuario is None:
        return
    usuario.usuario_nombre = cliente.cliente_nombre
    usuario.usuario_paterno = cliente.cliente_paterno
    usuario.usuario_materno = cliente.cliente_materno
    usuario.usuario_fechanac = cliente.cliente_fechanac
    usuario.usuario_sexo = cliente.cliente_sexo or usuario.usuario_sexo
    usuario.usuario_direccion = cliente.cliente_direccion or usuario.usuario_direccion
    usuario.usuario_email = cliente.cliente_email or usuario.usuario_email
    usuario.save(update_fields=['usuario_nombre', 'usuario_paterno', 'usuario_materno', 'usuario_fechanac',
                                'usuario_sexo', 'usuario_direccion', 'usuario_email'])

@requiere('ventas')
def detalle_cliente(request, clien_id):
    cliente = get_object_or_404(TblCliente, pk=clien_id)

    # Historial de compras del cliente (las anuladas se listan, pero no suman en los totales)
    compras = (TblVenta.objects.filter(cliente=cliente)
               .select_related('metodo_pago').order_by('-venta_fecha_venta', '-venta_id'))
    resumen = compras.filter(venta_eliminado=False).aggregate(
        cantidad=Count('venta_id'), total=Sum('venta_total'), ultima=Max('venta_fecha_venta'))

    context = {
        'breadcrumbs': [['Clientes','/lista_clientes/'],['Detalle de cliente','']],
        'menu_padre': 'ventas',
        'menu_hijo': 'clientes',
        'cliente': cliente,
        'compras': compras,
        'resumen_compras': resumen,
    }

    return render(request, 'tienda/detalle_cliente.html', context)

#### VENTAS ####
@requiere('ventas')
def lista_ventas(request):
    ventas = (
        TblVenta.objects
        .select_related('cliente', 'usuario', 'metodo_pago')
        .prefetch_related('tblfinanciamiento_set')
        .annotate(
            prioridad=Case(
                When(venta_online=True, venta_online_entregado=False, venta_eliminado=False, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by('prioridad', '-venta_fecha_venta')
    )

    ventas_estado = []
    for venta in ventas:
        metodo = venta.metodo_pago.metodo_pago_descrip.lower()
        if venta.venta_eliminado:
            estado = 'ANULADA'
        elif metodo == 'efectivo':
            estado = 'PAGADO'
        else:
            financiamientos = venta.tblfinanciamiento_set.all()
            if not financiamientos.exists():
                estado = 'PAGADO'
            elif all(f.financia_estado == 'PAGADO' for f in financiamientos):
                estado = 'PAGADO'
            else:
                estado = 'PEND. DE PAGO'
        
        ventas_estado.append({
            'venta': venta,
            'estado': estado,
        })

    context = {
        'breadcrumbs': [['Ventas', '']],
        'menu_padre': 'ventas',
        'menu_hijo': 'ventas',
        'ventas_estado': ventas_estado,
    }

    return render(request, 'tienda/lista_ventas.html', context)

@require_POST
@requiere('ventas')
def confirmar_entrega_articulo(request, venta_id):
    venta = get_object_or_404(TblVenta, venta_id=venta_id)

    nuevo_estado = not venta.venta_online_entregado
    venta.venta_online_entregado = nuevo_estado
    venta.save()

    # Actualizamos la salida relacionada (si existe)
    TblSalida.objects.filter(venta=venta).update(salida_online_entregado=nuevo_estado)

    return JsonResponse({"message": 'Se ha confirmado la entrega correctamente.'})

@transaction.atomic
@requiere('ventas')
def agregar_venta(request):
    if request.method == 'POST':
        try:
            cliente_id = request.POST.get('cliente')
            tipo_comprobante = request.POST.get('venta_tipo_comprobante')
            nro_documento = request.POST.get('venta_nro_documento')
            metodo_pago_id = request.POST.get('metodo_pago')
            usuario_id = request.user.id

            subtotal = float(request.POST.get('venta_subtotal'))
            igv = float(request.POST.get('igv'))
            costo_igv = float(request.POST.get('venta_igv'))
            total = float(request.POST.get('venta_total'))
            monto_efectivo = float(request.POST.get('monto_efectivo'))
            monto_transferencia = float(request.POST.get('monto_transferencia', 0) or 0)

            if abs((monto_efectivo + monto_transferencia) - total) > 0.01:
                messages.error(request, "El monto en efectivo y transferencia no suman el total de la venta.")
                return redirect("agregar_venta")

            metodo_pago_nombre = TblMetodoPago.objects.filter(metodo_pago_id=metodo_pago_id).values_list('metodo_pago_descrip', flat=True).first()
            requiere_comprobante = (metodo_pago_nombre or '').lower() in ['transferencia', 'efectivo/transferencia']
            comprobante_transferencia = request.FILES.get('comprobante_transferencia')
            comprobante_procesado = None

            if requiere_comprobante:
                if not comprobante_transferencia:
                    messages.error(request, "Debe adjuntar el comprobante de transferencia.")
                    return redirect("agregar_venta")
                extensiones_permitidas = ['.jpg', '.jpeg', '.png']
                if not any(comprobante_transferencia.name.lower().endswith(ext) for ext in extensiones_permitidas):
                    messages.error(request, "El comprobante de transferencia debe ser una imagen (.jpg, .jpeg, .png).")
                    return redirect("agregar_venta")
            if comprobante_transferencia:
                try:   # se procesa antes de crear la venta: si la imagen no sirve, no se crea nada
                    comprobante_procesado = procesar_imagen(comprobante_transferencia, 'COMPROBANTE')
                except ImagenInvalida as e:
                    messages.error(request, f"Comprobante de transferencia: {e}")
                    return redirect("agregar_venta")

            tipo_doc_obj = TblTipoDocAlmacen.objects.get(tipo_doc_almacen_descripcion=tipo_comprobante)

            fch_act = timezone.now()

            # 1. Guardar TblVenta
            try:
                venta = TblVenta.objects.create(
                    venta_fecha_venta=fch_act,
                    venta_tipo_comprobante=tipo_comprobante,
                    venta_nro_documento=nro_documento,
                    venta_monto_efectivo=monto_efectivo,
                    venta_monto_transferencia=monto_transferencia,
                    venta_subtotal=subtotal,
                    venta_igv=igv,
                    venta_costo_igv=costo_igv,
                    venta_total=total,
                    metodo_pago_id=metodo_pago_id,
                    cliente_id=cliente_id,
                    usuario_id=usuario_id
                )

                if comprobante_procesado:
                    # La imagen vive en tbl_comprobante_pago (FK a la venta); en la venta queda el nombre original
                    TblComprobantePago.guardar(comprobante_procesado, comprobante_transferencia.name, usuario=request.user, venta=venta)
                    venta.venta_comprob_transferencia = comprobante_transferencia.name[:255]
                    venta.save()
            except Exception as e:
                print("Error al guardar TblVenta:", e)
                raise

            # 2. Guardar TblDetVenta
            try:
                productos_json = request.POST.get('productos_json')
                total_productos = json.loads(productos_json)
                for item in total_productos:
                    # obtener costo vigente al momento de vender
                    try:
                        kv = TblKardex.objects.filter(prod_id=item['id']).first()
                        costo_vigente = float(kv.kardex_precio_vigente) if kv else 0.0
                    except Exception:
                        costo_vigente = 0.0

                    # Productos con variantes: la línea trae la variante elegida (color/talla) y debe tener stock
                    producto_item = TblProducto.objects.get(pk=item['id'])
                    variante = resolver_variante(producto_item, item.get('variante_id'), item['cantidad'])

                    TblDetVenta.objects.create(
                        venta=venta,
                        prod_id=item['id'],
                        prod_var=variante,
                        det_venta_cantidad=item['cantidad'],
                        det_venta_precio_unitario=float(item['precio']),
                        det_venta_subtotal=float(item['costo']),
                        det_venta_dcto=float(item['descuentoT']),
                        det_venta_total=float(item['subtotal']),
                        det_venta_precio_costo=costo_vigente
                    )
            except Exception as e:
                print("Error al guardar TblDetVenta:", e)
                raise

            # 3. Guardar TblSalida
            try:
                salida = TblSalida.objects.create(
                    salida_fecha=fch_act,
                    salida_num_doc=nro_documento,
                    salida_subtotal=subtotal,
                    salida_igv=igv,
                    salida_costo_igv=costo_igv,
                    salida_costo_total=total,
                    salida_motivo='VENTA',
                    tipo_doc_almacen_id=tipo_doc_obj.tipo_doc_almacen_id,
                    venta=venta,
                    usuario_id=usuario_id
                )
            except Exception as e:
                print("Error al guardar TblSalida:", e)
                raise

            # 4. Guardar TblDetSalida
            try:
                for item in total_productos:
                    cantidad = item['cantidad']
                    subtotal_item = float(item['subtotal'])
                    precio_salida = float(subtotal_item / cantidad if cantidad else 0)

                    producto_venta = TblProducto.objects.get(pk=item['id'])
                    variante = resolver_variante(producto_venta, item.get('variante_id'), cantidad)

                    det_salida = TblDetSalida.objects.create(
                        salida=salida,
                        prod_id=item['id'],
                        prod_var=variante,
                        det_salida_cantidad=cantidad,
                        det_salida_sub_total=subtotal_item,
                        det_salida_precio_salida=precio_salida
                    )

                    # Series de la moto (del color elegido), contador de la variante y kardex
                    descontar_stock(producto_venta, variante, cantidad, det_salida, fch_act)

            except Exception as e:
                print("Error al guardar TblDetSalida o actualizar series:", e)
                raise

            messages.success(request, "Venta registrada correctamente.")
            url = reverse('lista_ventas') # vista del listado de ventas
            query_string = urlencode({'pdf': venta.venta_id})
            full_url = f'{url}?{query_string}'
            return redirect(full_url)

        except Exception as e:
            print("ERROR AL GUARDAR VENTA:", e)
            transaction.set_rollback(True)

            # Extraer mensaje SQL si viene de procedimiento
            mensaje_mysql = str(e)
            if hasattr(e, 'args') and len(e.args) > 1:
                mensaje_mysql = e.args[1]

            messages.error(request, f"Ocurrió un error: {mensaje_mysql}")
            return redirect("agregar_venta")       
    else:
        # Vista GET: cargar formulario
        clientes = TblCliente.objects.all()
        comprobantes = TblTipoDocAlmacen.objects.filter(tipo_doc_almacen_tipo='ES')
        metodos_pago = TblMetodoPago.objects.exclude(metodo_pago_descrip__iexact='credito')
        # El modal "Seleccionar artículos" solo ofrece productos con stock (sin kardex o con stock 0 no se pueden vender)
        productos = TblProducto.objects.filter(prod_estado=True, tblkardex__kardex_stock_actual__gt=0).select_related('tblkardex')
        nro_documento = f"V-{TblVenta.objects.count() + 1:05d}"
        
        tipo_seleccionado_id = request.GET.get('tipo_doc_id')

        if tipo_seleccionado_id:
            tipo_doc = TblTipoDocAlmacen.objects.filter(pk=tipo_seleccionado_id).first()
            if tipo_doc:
                tipo_descrip = tipo_doc.tipo_doc_almacen_descripcion # boleta o factura
            else:
                return JsonResponse({'numero': ''})  # En caso no exista tipo doc.
            
            if tipo_descrip == "Boleta":
                tipo_cod_prefijo = 'B001'
            elif tipo_descrip == 'Factura':
                tipo_cod_prefijo = 'F001'
            else:
                return JsonResponse({'numero': ''})  # En caso de un tipo inesperado
            
            # Obtener las ventas que tienen ese tipo_descrip
            ventas = TblVenta.objects.filter(
                venta_tipo_comprobante=tipo_descrip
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
            numero_generado = f"{tipo_cod_prefijo}-{nuevo_num:08d}"

            return JsonResponse({'numero': numero_generado})


        context = {
            'breadcrumbs': [['Ventas','/lista_ventas/'],['Registro de nueva venta','']],
            'menu_padre': 'ventas',
            'menu_hijo': 'ventas',
            'clientes': clientes,
            'comprobantes': comprobantes,
            'metodos_pago': metodos_pago,
            'productos': productos,
            'variantes_venta': variantes_para_venta(),
            'nro_documento': nro_documento
        }
        return render(request, 'tienda/agregar_venta.html', context)

def numero_a_letras(numero):
    parte_entera = int(numero)
    parte_decimal = int(round((numero - parte_entera) * 100))

    texto = num2words(parte_entera, lang='es').upper()
    return f"{texto} Y {parte_decimal:02d}/100 NUEVOS SOLES"

@requiere('ventas')
def generar_pdf_venta(request, venta_id):
    venta = get_object_or_404(TblVenta, pk=venta_id)
    detalle_venta = TblDetVenta.objects.filter(venta=venta).select_related('prod', 'prod_var')
    financiamiento = TblFinanciamiento.objects.filter(venta=venta).first()
    detalle_financiamiento = TblDetFinanciamiento.objects.filter(financia=financiamiento) if financiamiento else []

    descuento_total = sum(item.det_venta_dcto for item in detalle_venta)
    total_letras = numero_a_letras(venta.venta_total)
    detalle_venta, relleno_altura = preparar_detalle_pdf(venta, detalle_venta)

    context = {
        'venta': venta,
        'detalle_venta': detalle_venta,
        'financiamiento': financiamiento,
        'detalle_financiamiento': detalle_financiamiento,
        'descuento_total': descuento_total,
        'total_letras': total_letras,
        'relleno_altura': relleno_altura,
        'logo_path': ruta_logo_pdf(),
    }

    template_path = 'tienda/venta_pdf.html'
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="venta_{venta_id}.pdf"'
    
    template = get_template(template_path)
    html = template.render(context)

    pisa_status = pisa.CreatePDF(html, dest=response)
    if pisa_status.err:
        return HttpResponse('Error al generar el PDF', status=500)
    
    return response

@requiere('ventas')
def detalle_venta(request, venta_id):
    try:
        venta = get_object_or_404(TblVenta, pk=venta_id)
        detalle_venta = list(TblDetVenta.objects.filter(venta=venta).select_related('prod', 'prod_var'))
        # Los precios de la venta incluyen IGV: se muestran también sin IGV (IGV de la propia venta, 18 por defecto)
        dos = Decimal('0.01')
        factor = 1 + Decimal(str(venta.venta_igv if venta.venta_igv is not None else 18)) / 100
        for item in detalle_venta:
            item.precio_sin_igv = ((item.det_venta_precio_unitario or 0) / factor).quantize(dos)
            item.total_sin_igv = ((item.det_venta_total or 0) / factor).quantize(dos)
        financiamiento = TblFinanciamiento.objects.filter(venta=venta).first()
        detalle_financiamiento = TblDetFinanciamiento.objects.filter(financia=financiamiento).order_by('det_finan_fch_pago_max') if financiamiento else []

        # Obtener la primera cuota pendiente
        primera_pend_id = None
        for cuota in detalle_financiamiento:
            if cuota.det_finan_estado_pago=="PENDIENTE" and not cuota.det_finan_comprob_imagen:
                primera_pend_id = cuota.det_finan_id
                break

        descuento_total = sum(item.det_venta_dcto for item in detalle_venta)

        context = {
            'breadcrumbs': [['Ventas','/lista_ventas/'],['Detalle venta','']],
            'menu_padre': 'ventas',
            'menu_hijo': 'ventas',
            'venta': venta,
            'detalle_venta': detalle_venta,
            'financiamiento': financiamiento,
            'detalle_financiamiento': detalle_financiamiento,
            'primera_pend_id': primera_pend_id,
            'descuento_total': descuento_total,
        }
        return render(request, 'tienda/detalle_venta.html', context)
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error en vista detalle_venta:")
        print(traceback.format_exc())
        messages.error(request, f"Ocurrió un error: {str(e)}")
        return redirect("lista_ventas")

@require_POST
@requiere('ventas')
def registrar_pago(request, cuota_id):
    try:
        cuota = TblDetFinanciamiento.objects.get(pk=cuota_id)
        imagen = request.FILES.get("imagen_pago")

        if imagen:
            extensiones_permitidas = ['.jpg', '.jpeg', '.png']
            nombre_archivo = imagen.name.lower()
            if not any(nombre_archivo.endswith(ext) for ext in extensiones_permitidas):
                return JsonResponse({"status": "error", "message": "Formato de imagen no permitido."}, status=400)

            try:   # se procesa antes de tocar la cuota: si la imagen no sirve, no se registra nada
                procesada = procesar_imagen(imagen, 'COMPROBANTE')
            except ImagenInvalida as e:
                return JsonResponse({"status": "error", "message": str(e)}, status=400)

            with transaction.atomic():
                # La imagen vive en tbl_comprobante_pago (FK a la cuota); en la cuota queda el nombre original
                TblComprobantePago.guardar(procesada, imagen.name, usuario=request.user, cuota=cuota)
                cuota.det_finan_comprob_imagen = imagen.name[:255]
                cuota.det_finan_estado_pago = "PAGADO"
                cuota.det_finan_fch_pago_realiza = timezone.localdate()
                cuota.save()

                # Verificar si todas las cuotas están pagadas
                todas_pagadas = not TblDetFinanciamiento.objects.filter(
                    financia=cuota.financia,
                    det_finan_estado_pago='PENDIENTE',
                    det_finan_comprob_imagen__isnull=True
                ).exists()

                if todas_pagadas:
                    cuota.financia.financia_estado = "PAGADO"
                    cuota.financia.save()

            return JsonResponse({"status": "success", "message": "Pago registrado correctamente."})
        else:
            return JsonResponse({"status": "error", "message": "Debe subir una imagen."}, status=400)

    except Exception as e:
        print(traceback.format_exc())
        return JsonResponse({"status": "error", "message": f"Ocurrió un error al registrar el pago: {str(e)}"}, status=500)


def _bloqueos_anulacion_venta(venta):
    """Motivos por los que NO se puede anular la venta (lista vacía = se puede).
    La devolución al almacén se hace al costo con que se vendió, así que no importan los movimientos posteriores."""
    if venta.venta_eliminado:
        return [f"La venta N° {venta.venta_id} ya está anulada."]
    bloqueos = []
    if TblDetFinanciamiento.objects.filter(financia__venta=venta, det_finan_estado_pago='PAGADO').exists():
        bloqueos.append("Tiene cuotas del financiamiento ya pagadas: la devolución del dinero no está cubierta por el sistema.")
    for ds in TblDetSalida.objects.filter(salida__venta=venta, salida__salida_eliminado=False).select_related('prod', 'prod_var'):
        if ds.prod_var is not None and not ds.prod_var.prod_var_estado:
            bloqueos.append(f"{ds.prod.prod_nombre}: la variante {ds.prod_var.prod_var_codigo} está inactiva y no puede recibir stock. Actívala en Editar producto.")
    return bloqueos


@transaction.atomic
@requiere('ventas')
def anular_venta(request, venta_id):
    """Anula la venta: devuelve las unidades al almacén (series, variantes y kardex al costo con que se vendió) y la deja marcada."""
    if request.method != "POST":
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    venta = get_object_or_404(TblVenta.objects.select_for_update(), pk=venta_id)
    motivo = (request.POST.get("motivo") or "").strip()
    if len(motivo) < 5:
        return JsonResponse({'ok': False, 'mensaje': 'Escribe el motivo de la anulación (mínimo 5 caracteres).'}, status=400)
    if len(motivo) > 200:
        return JsonResponse({'ok': False, 'mensaje': 'El motivo no puede pasar de 200 caracteres.'}, status=400)

    bloqueos = _bloqueos_anulacion_venta(venta)
    if bloqueos:
        return JsonResponse({'ok': False, 'mensaje': 'No se puede anular esta venta.', 'bloqueos': bloqueos}, status=409)

    try:
        ahora = timezone.now()
        # Series y contador de cada variante (las líneas de la salida llevan la variante y las series vendidas)
        for ds in TblDetSalida.objects.filter(salida__venta=venta).select_related('prod'):
            TblProductoSerie.objects.filter(det_salida=ds).update(prod_ser_estado=1, prod_ser_fecha_sit=ahora, det_salida=None)
            if ds.prod_var_id and ds.det_salida_cantidad:
                mover_variante('ENTRADA', ds.prod_var_id, ds.det_salida_cantidad)
        # Kardex: al costo congelado en la venta (si es una venta anterior a ese campo, al costo vigente)
        for dv in TblDetVenta.objects.filter(venta=venta):
            costo = dv.det_venta_precio_costo
            if not costo:
                kardex = TblKardex.objects.filter(prod_id=dv.prod_id).first()
                costo = kardex.kardex_precio_vigente if kardex else Decimal('0')
            with connection.cursor() as cursor:
                cursor.callproc("sp_revertir_salida", [dv.prod_id, dv.det_venta_cantidad, costo])

        TblSalida.objects.filter(venta=venta).update(salida_eliminado=True)
        TblFinanciamiento.objects.filter(venta=venta).update(financia_estado='ANULADO')
        venta.venta_eliminado = True
        venta.venta_anulada_fecha = ahora
        venta.venta_anulada_usuario = request.user
        venta.venta_anulada_motivo = motivo
        venta.save(update_fields=['venta_eliminado', 'venta_anulada_fecha', 'venta_anulada_usuario', 'venta_anulada_motivo'])
    except Exception as e:
        transaction.set_rollback(True)
        print(traceback.format_exc())
        mensaje_mysql = e.args[1] if len(getattr(e, 'args', ())) > 1 else str(e)
        return JsonResponse({'ok': False, 'mensaje': f'Ocurrió un error: {mensaje_mysql}'}, status=500)

    messages.success(request, f"Venta N° {venta.venta_id} anulada. Las unidades volvieron al almacén.")
    return JsonResponse({'ok': True, 'mensaje': 'Venta anulada.'})


def _servir_comprobante(request, comprobante, nombre_antiguo):
    """Entrega un comprobante guardado en MySQL (tbl_comprobante_pago) con ETag. Son datos privados: la vista que lo llama exige
    sesión y permiso de ventas, y la respuesta no se cachea en proxies (`private`). ?m=1 = miniatura.
    Si todavía no hay fila (antes de ejecutar `importar_comprobantes`) redirige al archivo antiguo de staticfiles/tienda/img/comprobantes."""
    if comprobante is None:
        if not nombre_antiguo:
            raise Http404('No hay comprobante.')
        return HttpResponseRedirect(static('tienda/img/comprobantes/' + nombre_antiguo))
    miniatura = request.GET.get('m') == '1'
    etag = f'"{comprobante.comprobante_hash}{"-m" if miniatura else ""}"'
    if request.headers.get('If-None-Match') == etag:
        respuesta = HttpResponseNotModified()
    else:
        contenido = comprobante.comprobante_miniatura if miniatura and comprobante.comprobante_miniatura else comprobante.comprobante_datos
        respuesta = HttpResponse(bytes(contenido), content_type=comprobante.comprobante_mime)
    respuesta['ETag'] = etag
    respuesta['Cache-Control'] = 'private, no-cache'
    return respuesta


@requiere('ventas')
def comprobante_venta(request, venta_id):
    """Comprobante de transferencia de una venta."""
    venta = get_object_or_404(TblVenta.objects.only('venta_id', 'venta_comprob_transferencia'), pk=venta_id)
    comprobante = TblComprobantePago.objects.filter(venta_id=venta_id).first()
    return _servir_comprobante(request, comprobante, venta.venta_comprob_transferencia)


@requiere('ventas')
def comprobante_cuota(request, cuota_id):
    """Comprobante de pago de una cuota de financiamiento."""
    cuota = get_object_or_404(TblDetFinanciamiento.objects.only('det_finan_id', 'det_finan_comprob_imagen'), pk=cuota_id)
    comprobante = TblComprobantePago.objects.filter(det_finan_id=cuota_id).first()
    return _servir_comprobante(request, comprobante, cuota.det_finan_comprob_imagen)


@transaction.atomic
@requiere('ventas')
def editar_venta(request, venta_id):
    """Edita el cliente y la forma de pago de la venta (método, montos y comprobante de transferencia).

    Productos, cantidades, precios y totales NO se editan: el stock y el kardex salieron con ellos; para corregirlos hay que anular la venta."""
    venta = get_object_or_404(TblVenta, pk=venta_id)
    if venta.venta_eliminado:
        messages.error(request, f"La venta N° {venta.venta_id} está anulada: ya no se puede editar.")
        return redirect("detalle_venta", venta_id=venta_id)
    if venta.venta_online:
        messages.error(request, "Las ventas online no se editan: el pago y el cliente vienen de la compra en la tienda.")
        return redirect("detalle_venta", venta_id=venta_id)

    con_financiamiento = TblFinanciamiento.objects.filter(venta=venta).exists()

    if request.method == "POST":
        def error(mensaje):
            transaction.set_rollback(True)
            messages.error(request, mensaje)
            return redirect("editar_venta", venta_id=venta_id)

        try:
            cliente_id = request.POST.get("cliente")
            if not TblCliente.objects.filter(pk=cliente_id).exists():
                return error("El cliente elegido no existe.")

            metodo_id = venta.metodo_pago_id
            efectivo = venta.venta_monto_efectivo
            transferencia = venta.venta_monto_transferencia
            comprobante = request.FILES.get("comprobante_transferencia")
            if not con_financiamiento:
                metodo_id = int(request.POST.get("metodo_pago") or 0)
                metodo = TblMetodoPago.objects.filter(pk=metodo_id).exclude(metodo_pago_descrip__iexact='credito').first()
                if metodo is None:
                    return error("El método de pago elegido no es válido.")
                efectivo = Decimal(request.POST.get("monto_efectivo") or 0)
                transferencia = Decimal(request.POST.get("monto_transferencia") or 0)
                if efectivo < 0 or transferencia < 0 or abs((efectivo + transferencia) - venta.venta_total) > Decimal('0.01'):
                    return error(f"El efectivo y la transferencia deben sumar el total de la venta (S/ {venta.venta_total}).")
                nombre_metodo = metodo.metodo_pago_descrip.lower()
                if nombre_metodo == 'efectivo' and transferencia > 0:
                    return error("Con pago en efectivo no puede haber monto por transferencia.")
                if nombre_metodo == 'transferencia' and efectivo > 0:
                    return error("Con pago por transferencia no puede haber monto en efectivo.")
                if nombre_metodo in ('transferencia', 'efectivo/transferencia'):
                    if not comprobante and not venta.venta_comprob_transferencia:
                        return error("Debe adjuntar el comprobante de transferencia.")
                else:
                    transferencia = None
            if comprobante:
                if not comprobante.name.lower().endswith(('.jpg', '.jpeg', '.png')):
                    return error("El comprobante de transferencia debe ser una imagen (.jpg, .jpeg, .png).")
                try:
                    procesada = procesar_imagen(comprobante, 'COMPROBANTE')
                except ImagenInvalida as e:
                    return error(f"Comprobante de transferencia: {e}")
                # La imagen vive en tbl_comprobante_pago (FK a la venta); en la venta queda el nombre original.
                # Va dentro de la transacción de la vista: si algo falla después, `error` la revierte.
                TblComprobantePago.guardar(procesada, comprobante.name, usuario=request.user, venta=venta)
                venta.venta_comprob_transferencia = comprobante.name[:255]

            venta.cliente_id = cliente_id
            venta.metodo_pago_id = metodo_id
            venta.venta_monto_efectivo = efectivo
            venta.venta_monto_transferencia = transferencia
            venta.save(update_fields=['cliente', 'metodo_pago', 'venta_monto_efectivo', 'venta_monto_transferencia', 'venta_comprob_transferencia'])
            messages.success(request, "Venta actualizada correctamente.")
            return redirect("detalle_venta", venta_id=venta_id)
        except Exception as e:
            print(traceback.format_exc())
            return error(f"Ocurrió un error: {e}")

    context = {
        'breadcrumbs': [['Ventas', '/lista_ventas/'], ['Editar venta', '']],
        'menu_padre': 'ventas',
        'menu_hijo': 'ventas',
        'venta': venta,
        'detalle_venta': TblDetVenta.objects.filter(venta=venta).select_related('prod', 'prod_var'),
        'clientes': TblCliente.objects.all(),
        'metodos_pago': TblMetodoPago.objects.exclude(metodo_pago_descrip__iexact='credito'),
        'con_financiamiento': con_financiamiento,
    }
    return render(request, 'tienda/editar_venta.html', context)


#### SALIDAS ####
@requiere('almacen_ver')
def lista_salidas(request):
    salidas = TblSalida.objects.select_related('tipo_doc_almacen', 'usuario').filter(salida_eliminado=False)

    context = {
        'breadcrumbs': [['Salidas', '']],
        'menu_padre': 'almacen',
        'menu_hijo': 'salidas',
        'salidas': salidas,
    }

    return render(request, 'tienda/lista_salidas.html', context)

@requiere('almacen_ver')
def detalle_salida(request, salida_id):
    try:
        salida = get_object_or_404(
            TblSalida.objects.select_related('tipo_doc_almacen', 'usuario', 'venta'), pk=salida_id)
        detalles = list(TblDetSalida.objects.filter(salida=salida).select_related('prod', 'prod_var'))

        # Series (chasis / motor) que salieron en cada línea
        series = TblProductoSerie.objects.filter(det_salida__in=detalles).order_by('prod_ser_nro_chasis')
        series_por_linea = {}
        for s in series:
            series_por_linea.setdefault(s.det_salida_id, []).append(s)
        # Los precios de la salida incluyen IGV: se muestran también sin IGV (IGV de la propia salida, 18 por defecto)
        dos = Decimal('0.01')
        factor = 1 + Decimal(str(salida.salida_igv if salida.salida_igv is not None else 18)) / 100
        for d in detalles:
            d.series = series_por_linea.get(d.det_salida_id, [])
            d.precio_sin_igv = ((d.det_salida_precio_salida or 0) / factor).quantize(dos)
            d.total_sin_igv = ((d.det_salida_sub_total or 0) / factor).quantize(dos)

        context = {
            'breadcrumbs': [['Salidas','/lista_salidas/'],['Detalle salida','']],
            'menu_padre': 'almacen',
            'menu_hijo': 'salidas',
            'salida': salida,
            'detalles': detalles,
        }
        return render(request, 'tienda/detalle_salida.html', context)
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error en vista detalle_salida:")
        print(traceback.format_exc())
        messages.error(request, f"Ocurrió un error: {str(e)}")
        return redirect("lista_salidas")

@transaction.atomic
@requiere('almacen_editar')
def agregar_salida(request):
    if request.method == "POST":
        try:
            tipo_doc_des = request.POST.get("tipo_doc")
            salida_num_doc = request.POST.get("salida_num_doc")
            salida_igv = float(request.POST.get("salida_igv", 0))
            salida_subtotal = float(request.POST.get("subtotal_salida") or 0)
            salida_monto_igv = float(request.POST.get("montoIgv_salida") or 0)
            salida_total = float(request.POST.get("total_salida") or 0)
            salida_motivo = request.POST.get("salida_motivo")

            articulos_json = request.POST.get("articulos")  # Este es un JSON con los productos
            articulos = json.loads(articulos_json)

            # Buscar el tipo de documento
            tipo_doc_alm = TblTipoDocAlmacen.objects.filter(tipo_doc_almacen_descripcion__iexact=tipo_doc_des).first()
            if not tipo_doc_alm:
                messages.error(request, "No existe tipo documento.")
                return redirect("agregar_salida")
            tipo_doc_id = tipo_doc_alm.tipo_doc_almacen_id

            if not articulos:
                messages.error(request, "Debe agregar al menos un producto.")
                return redirect("agregar_salida")

            for art in articulos:
                if art["cantidad"] <= 0:
                    messages.error(request, "Cantidad debe ser mayor a cero.")
                    return redirect("agregar_salida")
                if art["precio"] < 0:
                    messages.error(request, "Precio deben ser mayor o igual a cero.")
                    return redirect("agregar_salida")
                # Un producto con variantes debe traer la variante elegida (color/talla) y tener stock en ella
                producto_salida = TblProducto.objects.filter(pk=art["id"]).first()
                if producto_salida is None:
                    messages.error(request, f"El producto {art['id']} no existe.")
                    return redirect("agregar_salida")
                try:
                    resolver_variante(producto_salida, art.get("variante_id"), art["cantidad"])
                except ErrorVariantes as error:
                    messages.error(request, str(error))
                    return redirect("agregar_salida")

            # Guardar salida
            salida = TblSalida.objects.create(
                salida_fecha=timezone.now(),  #salida_fecha,
                salida_num_doc=salida_num_doc,
                salida_subtotal=salida_subtotal,
                salida_costo_igv=salida_monto_igv,
                salida_igv=salida_igv,
                salida_costo_total=salida_total,
                salida_motivo=salida_motivo,
                tipo_doc_almacen_id=tipo_doc_id,
                usuario_id=request.user.id
            )

            # Guardar detalle por producto
            fch_salida = timezone.now()
            for art in articulos:
                producto_salida = TblProducto.objects.get(pk=art["id"])
                variante = resolver_variante(producto_salida, art.get("variante_id"), art["cantidad"])
                det_salida = TblDetSalida.objects.create(
                    salida=salida,
                    prod_id=art["id"],
                    prod_var=variante,
                    det_salida_cantidad=art["cantidad"],
                    det_salida_precio_salida=art["precio"],
                    det_salida_sub_total=art["subtotal"]
                )

                # Series de la moto (del color elegido), contador de la variante y kardex
                descontar_stock(producto_salida, variante, art["cantidad"], det_salida, fch_salida)

            messages.success(request, "Salida registrada correctamente.")
            return redirect("lista_salidas")  # Ccambia a la vista de listado

        except Exception as e:
            # Marcar rollback si ocurre error
            transaction.set_rollback(True)

            # Extraer mensaje SQL si viene de procedimiento
            mensaje_mysql = str(e)
            if hasattr(e, 'args') and len(e.args) > 1:
                mensaje_mysql = e.args[1]

            messages.error(request, f"Ocurrió un error: {mensaje_mysql}")
            return redirect("agregar_salida")

    tipo_doc = TblTipoDocAlmacen.objects.filter(tipo_doc_almacen_tipo='SI').first()
    if tipo_doc:
        tipo_doc_des=tipo_doc.tipo_doc_almacen_descripcion
    else:
        tipo_doc_des = 'Salida interna'
    productos = TblProducto.objects.filter(prod_estado=True).select_related('tblkardex')
    # Obtener las salidas que tienen ese tipo_cod_prefijo
    salidas = TblSalida.objects.filter(tipo_doc_almacen__tipo_doc_almacen_tipo='SI')
    nro_documento = f"SI-{salidas.count() + 1:05d}"
    
    context = {
        'breadcrumbs': [['Salidas','/lista_salidas/'],['Registro de nueva salida','']],
        'menu_padre': 'almacen',
        'menu_hijo': 'salidas',
        'tipo_doc_des': tipo_doc_des,
        'productos': productos,
        'variantes_salida': variantes_para_venta(),
        'nro_documento': nro_documento,
    }

    return render(request, 'tienda/agregar_salida.html', context)

#### REPORTES ####
@requiere('reportes')
def reportes_inicio(request):
    context = {
        'breadcrumbs': [['Reportes', '']],
        'menu_padre': 'reportes',
    }
    return render(request, 'tienda/reportes_inicio.html', context)

@requiere('reporte_costos')
def reporte_compras(request):
    proveedores = TblProveedor.objects.all()
    almacenistas = TblUsuario.objects.filter(cargo__cargo_emp_descrip__in=['Administrador', 'Compras'])  # registran las compras
    
    context = {
        'breadcrumbs': [['Reporte compras', '']],
        'menu_padre': 'reportes',
        'menu_hijo': 'reporte_compras',
        'proveedores': proveedores,
        'almacenistas': almacenistas,
    }

    return render(request, 'tienda/reporte_compras.html', context)

@requiere('reporte_costos')
def filtrar_compras(request):
    fecha_inicio = request.GET.get('fecha_inicio')
    fecha_fin = request.GET.get('fecha_fin')
    proveedor_id = request.GET.get('proveedor')
    usuario_id = request.GET.get('usuario')

    # Validar que si se proporciona una fecha, estén ambas
    if (fecha_inicio and not fecha_fin) or (fecha_fin and not fecha_inicio):
        return JsonResponse({'error': 'Debe seleccionar un rango de fechas completo.'}, status=400)

    filtros = Q()
    if fecha_inicio and fecha_fin:
        filtros &= Q(entrada_fecha__gte=inicio_dia(fecha_inicio), entrada_fecha__lt=fin_dia_exclusivo(fecha_fin))
    if proveedor_id != "":
        filtros &= Q(proveedor_id=proveedor_id)
    if usuario_id != "":
        filtros &= Q(usuario_id=usuario_id)

    compras = TblEntrada.objects.filter(filtros, entrada_anulada=False).select_related('usuario', 'proveedor', 'tipo_doc_almacen')

    data = []
    for c in compras:
        data.append({
            'fecha': timezone.localtime(c.entrada_fecha).strftime('%Y-%m-%d'),
            'usuario': c.usuario.usuario_nombre,
            'proveedor': c.proveedor.proveedor_nombre,
            'tipo_doc': c.tipo_doc_almacen.tipo_doc_almacen_descripcion,
            'numero_doc': c.entrada_num_doc,
            'costo_total': float(c.entrada_costo_total),
            'igv': float(c.entrada_igv)
        })

    return JsonResponse({'compras': data})

@requiere('reporte_costos')
def reporte_salidas(request):
    clientes = TblCliente.objects.all()
    registradores = TblUsuario.objects.filter(
        cargo__cargo_emp_descrip__in=['Almacenero', 'Administrador', 'Vendedor']
    )
    
    context = {
        'breadcrumbs': [['Reporte salidas', '']],
        'menu_padre': 'reportes',
        'menu_hijo': 'reporte_salidas',
        'clientes': clientes,
        'registradores': registradores,
    }

    return render(request, 'tienda/reporte_salidas.html', context)

@requiere('reporte_costos')
def filtrar_salidas(request):
    fecha_inicio = request.GET.get('fecha_inicio')
    fecha_fin = request.GET.get('fecha_fin')
    usuario_id = request.GET.get('usuario')

    # Validar que si se proporciona una fecha, estén ambas
    if (fecha_inicio and not fecha_fin) or (fecha_fin and not fecha_inicio):
        return JsonResponse({'error': 'Debe seleccionar un rango de fechas completo.'}, status=400)

    filtros = Q()
    if fecha_inicio and fecha_fin:
        filtros &= Q(salida_fecha__gte=inicio_dia(fecha_inicio), salida_fecha__lt=fin_dia_exclusivo(fecha_fin))
    if usuario_id != "":
        filtros &= Q(usuario_id=usuario_id)

    salidas = TblSalida.objects.filter(filtros, salida_eliminado=False).select_related('usuario', 'tipo_doc_almacen')

    # Costo de mercancia por salida.
    # tbl_det_venta no tiene FK directa a tbl_salida; se enlaza por venta_id.
    venta_ids = [c.venta_id for c in salidas if c.venta_id]
    costo_por_venta = dict(
        TblDetVenta.objects.filter(venta_id__in=venta_ids)
        .values('venta_id')
        .annotate(costo=Sum(F('det_venta_cantidad') * F('det_venta_precio_costo')))
        .values_list('venta_id', 'costo')
    )

    data = []
    for c in salidas:
        costo_merc = float(costo_por_venta.get(c.venta_id, 0) or 0)
        data.append({
            'fecha': timezone.localtime(c.salida_fecha).strftime('%Y-%m-%d'),
            'usuario': f"{c.usuario.usuario_nombre} {c.usuario.usuario_paterno}",
            'tipo_doc': c.tipo_doc_almacen.tipo_doc_almacen_descripcion,
            'numero_doc': c.salida_num_doc,
            'motivo': c.salida_motivo,
            'costo_total': float(c.salida_costo_total),
            'costo_mercancia': costo_merc,
            'total_igv': float(c.salida_costo_igv)
        })

    return JsonResponse({'salidas': data})

@requiere('reporte_movimientos')
def reporte_mov_productos(request):
    try:
        productos = TblProducto.objects.filter(tbldetentrada__isnull=False).distinct()
        context = {
            'breadcrumbs': [['Reportes', '']],
            'menu_padre': 'reportes',
            'menu_hijo': 'reporte_mov_productos',
            'productos': productos,
        }

        return render(request, 'tienda/reporte_mov_productos.html', context)
    except Exception as e:
        # Mostrar el error solo en la consola
        print("Error en vista reporte:")
        print(traceback.format_exc())
        messages.error(request, f"Ocurrió un error: {str(e)}")
        return redirect("home")

@requiere('reporte_movimientos')
def buscar_movimientos(request):
    if request.method == 'POST':
        data = []
        fecha_inicio = request.POST.get('fecha_inicio')
        fecha_fin = request.POST.get('fecha_fin')
        producto_id = request.POST.get('producto_id')

        filtro_fecha = Q()
        if fecha_inicio:
            filtro_fecha &= Q(det_entrada__entrada__entrada_fecha__gte=fecha_inicio) | Q(det_salida__salida__salida_fecha__gte=fecha_inicio)
        if fecha_fin:
            filtro_fecha &= Q(det_entrada__entrada__entrada_fecha__lte=fecha_fin) | Q(det_salida__salida__salida_fecha__lte=fecha_fin)

        productos = TblProducto.objects.filter(tbldetentrada__isnull=False).distinct()
        
        if producto_id and producto_id != '0':
            productos = productos.filter(prod_id=producto_id)

        for producto in productos:
            movimientos = []

            # ENTRADAS
            entradas = TblDetEntrada.objects.filter(prod_id=producto, entrada__entrada_anulada=False)
            if fecha_inicio:
                entradas = entradas.filter(entrada__entrada_fecha__gte=inicio_dia(fecha_inicio))
            if fecha_fin:
                entradas = entradas.filter(entrada__entrada_fecha__lt=fin_dia_exclusivo(fecha_fin))

            for e in entradas:
                movimientos.append({
                    'fecha_mov': e.entrada.entrada_fecha,
                    'tipo_mov': 'ENTRADA',
                    'tipo_doc': e.entrada.tipo_doc_almacen.tipo_doc_almacen_descripcion,
                    'num_doc': e.entrada.entrada_num_doc,
                    'cant_entrada': e.det_entrada_cantidad,
                    'precio_entrada': float(e.det_entrada_precio_costo),
                    'cant_salida': 0,
                    'precio_salida': 0,
                    'referencia': f"Compra #{e.entrada.entrada_id}",
                    'usuario': e.entrada.usuario.usuario_nombre,
                    'total': float(e.det_entrada_precio_costo),
                })


            # SALIDAS
            salidas = TblDetSalida.objects.filter(prod_id=producto, salida__salida_eliminado=False)
            if fecha_inicio:
                salidas = salidas.filter(salida__salida_fecha__gte=inicio_dia(fecha_inicio))
            if fecha_fin:
                salidas = salidas.filter(salida__salida_fecha__lt=fin_dia_exclusivo(fecha_fin))

            for s in salidas:
                movimientos.append({
                    'fecha_mov': s.salida.salida_fecha,
                    'tipo_mov': 'SALIDA',
                    'tipo_doc': s.salida.tipo_doc_almacen.tipo_doc_almacen_descripcion,
                    'num_doc': s.salida.salida_num_doc,
                    'cant_entrada': 0,
                    'precio_entrada': 0,
                    'cant_salida': s.det_salida_cantidad,
                    'precio_salida': float(s.det_salida_precio_salida),
                    'referencia': f"Venta #{s.salida.venta_id}" if s.salida.venta_id else f"Salida #{s.salida.salida_id}",
                    'usuario': s.salida.usuario.usuario_nombre,
                    'total': float(s.det_salida_precio_salida or 0),
                })

            # Ordenamos todos los movimientos por fecha
            movimientos.sort(key=lambda x: x['fecha_mov'])

            # Cálculo del stock acumulado
            saldo = 0
            movimientos_final = []
            for mov in movimientos:
                saldo_antes = saldo
                saldo += mov['cant_entrada'] - mov['cant_salida']
                movimientos_final.append({
                    'grupo': producto.prod_grupo,
                    'producto_tipo': producto.prod_tipo,
                    'referencia': mov['referencia'],
                    'usuario': mov['usuario'],
                    'total': mov['total'],
                    'cambio': mov['cant_entrada'] - mov['cant_salida'],
                    'saldo_antes': saldo_antes,
                    'producto_modelo': producto.prod_modelo,
                    'producto_marca': producto.prod_marca,
                    'fecha_mov': timezone.localtime(mov['fecha_mov']).strftime('%Y-%m-%d %H:%M'),
                    'tipo_mov': mov['tipo_mov'],
                    'tipo_doc': mov['tipo_doc'],
                    'num_doc': mov['num_doc'],
                    'cant_entrada': mov['cant_entrada'] if mov['cant_entrada'] != 0 else '',
                    'precio_entrada': mov['precio_entrada'] if mov['cant_entrada'] != 0 else '',
                    'cant_salida': mov['cant_salida'] if mov['cant_salida'] != 0 else '',
                    'precio_salida': mov['precio_salida'] if mov['cant_salida'] != 0 else '',
                    'saldo': saldo
                })

            data.append({'producto': f"{producto.prod_modelo} - {producto.prod_marca}", 'movimientos': movimientos_final})

        return JsonResponse({'data': data})

@requiere('reporte_series')
def reporte_series_productos(request):
    productos = TblProducto.objects.filter(
        tbldetentrada__isnull=False
    ).distinct()

    context = {
        'breadcrumbs': [['Reportes', '']],
        'menu_padre': 'reportes',
        'menu_hijo': 'reporte_series_productos',
        'productos': productos,
    }

    return render(request, 'tienda/reporte_series_productos.html', context)

@requiere('reporte_series')
def buscar_series_productos(request):
    if request.method == 'POST':
        fecha_inicio = request.POST.get('fecha_inicio')
        fecha_fin = request.POST.get('fecha_fin')
        producto_id = request.POST.get('producto_id')

        series = TblProductoSerie.objects.select_related(
            'det_entrada__entrada',
            'det_entrada__prod',
            'det_entrada__entrada__tipo_doc_almacen',
            'det_salida__salida',
            'det_salida__salida__tipo_doc_almacen',
        )

        # Filtro por producto si no es '0'
        if producto_id and producto_id != '0':
            series = series.filter(det_entrada__prod__prod_id=producto_id)

        # Filtro por fechas
        if fecha_inicio:
            series = series.filter(det_entrada__entrada__entrada_fecha__gte=inicio_dia(fecha_inicio))
        if fecha_fin:
            series = series.filter(det_entrada__entrada__entrada_fecha__lt=fin_dia_exclusivo(fecha_fin))

        # Orden: producto (para agrupar bajo su separador), fecha de entrada desc,
        # estado (1 primero, luego 2); estado 1 por fecha_sit asc, estado 2 por fecha de salida desc
        series = series.annotate(
            orden_estado1=Case(When(prod_ser_estado=1, then=F('prod_ser_fecha_sit')), output_field=DateTimeField()),
            orden_estado2=Case(When(prod_ser_estado=2, then=F('det_salida__salida__salida_fecha')), output_field=DateTimeField()),
        ).order_by(
            'det_entrada__prod__prod_id',
            '-det_entrada__entrada__entrada_fecha',
            'prod_ser_estado',
            F('orden_estado1').asc(nulls_last=True),
            F('orden_estado2').desc(nulls_last=True),
        )

        datos = []
        productos_agregados = set()

        for serie in series:
            prod = serie.det_entrada.prod

            # Fila separadora solo si es un nuevo producto
            if prod.prod_id not in productos_agregados:
                datos.append({
                    'separador': True,
                    'producto': prod.prod_nombre,
                    'serie': '',
                    'nro_motor': '',
                    'producto_tipo': '',
                    'producto_detalle': '',
                    'fecha_sit': '',
                    'situacion': '',
                    'fecha_entrada': '',
                    'num_doc_entrada': '',
                    'tipo_doc_entrada': '',
                    'fecha_salida': '',
                    'num_doc_salida': '',
                    'tipo_doc_salida': '',
                })
                productos_agregados.add(prod.prod_id)

            # Fila de serie
            datos.append({
                'separador': False,
                'serie': serie.prod_ser_nro_chasis,
                'nro_motor': serie.prod_ser_nro_motor or '-',
                'producto_tipo': prod.prod_tipo,
                'producto_detalle': f"{prod.prod_marca} - {prod.prod_modelo}",
                'fecha_sit': timezone.localtime(serie.prod_ser_fecha_sit).strftime('%Y-%m-%d %H:%M'),
                'situacion': serie.prod_ser_estado,
                'fecha_entrada': timezone.localtime(serie.det_entrada.entrada.entrada_fecha).strftime('%Y-%m-%d %H:%M'),
                'num_doc_entrada': serie.det_entrada.entrada.entrada_num_doc,
                'tipo_doc_entrada': serie.det_entrada.entrada.tipo_doc_almacen.tipo_doc_almacen_descripcion,
                'fecha_salida': timezone.localtime(serie.det_salida.salida.salida_fecha).strftime('%Y-%m-%d %H:%M') if serie.det_salida else '',
                'num_doc_salida': serie.det_salida.salida.salida_num_doc if serie.det_salida else '',
                'tipo_doc_salida': serie.det_salida.salida.tipo_doc_almacen.tipo_doc_almacen_descripcion if serie.det_salida else '',
            })

        return JsonResponse({'datos': datos})

@requiere('reporte_costos')
def reporte_historial_precios(request):
    productos = TblProducto.objects.filter(tblkardex__isnull=False)

    context = {
        'breadcrumbs': [['Reportes', '']],
        'menu_padre': 'reportes',
        'menu_hijo': 'reporte_historial_precios',
        'productos': productos,
    }

    return render(request, 'tienda/reporte_historial_precios.html', context)

@requiere('reporte_costos')
def buscar_historial_precios(request):
    if request.method == 'POST':
        fecha_inicio = request.POST.get('fecha_inicio')
        fecha_fin = request.POST.get('fecha_fin')
        producto_id = request.POST.get('producto_id')

        periodos = VwPrecioVentaVigencia.objects.select_related('prod')

        if producto_id and producto_id != '0':
            periodos = periodos.filter(prod_id=producto_id)

        # Periodos que se solapan con el rango [fecha_inicio, fecha_fin]
        if fecha_fin:
            periodos = periodos.filter(fecha_inicio__lt=fin_dia_exclusivo(fecha_fin))
        if fecha_inicio:
            periodos = periodos.filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=inicio_dia(fecha_inicio)))

        # Un cambio en el mismo instante que el siguiente deja un periodo de duracion cero
        periodos = periodos.filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gt=F('fecha_inicio')))

        periodos = periodos.order_by('prod__prod_tipo', 'prod__prod_marca', 'prod__prod_modelo', 'prod_id', '-fecha_inicio')

        datos = []
        productos_agregados = set()

        for p in periodos:
            prod = p.prod

            if prod.prod_id not in productos_agregados:
                datos.append({
                    'separador': True,
                    'producto': prod.prod_nombre,
                    'fecha_inicio': '',
                    'fecha_fin': '',
                    'costo': '',
                    'margen': '',
                    'precio_venta': '',
                    'stock': '',
                })
                productos_agregados.add(prod.prod_id)

            datos.append({
                'separador': False,
                'fecha_inicio': timezone.localtime(p.fecha_inicio).strftime('%Y-%m-%d %H:%M'),
                'fecha_fin': timezone.localtime(p.fecha_fin).strftime('%Y-%m-%d %H:%M') if p.fecha_fin else 'Vigente',
                'costo': str(p.hist_costo),
                'margen': str(p.hist_margen),
                'precio_venta': str(p.hist_precio_venta) if p.hist_stock > 0 else 'Sin stock',
                'stock': p.hist_stock,
            })

        return JsonResponse({'datos': datos})

@requiere('reporte_costos')
def reporte_productos(request):
    productos = TblProducto.objects.filter(tblkardex__isnull=False).select_related('tblkardex')

    for producto in productos:
        producto.stock_actual = producto.tblkardex.kardex_stock_actual
        producto.precio_vigente = producto.tblkardex.precio_venta

    context = {
        'breadcrumbs': [['reportes', '']],
        'menu_padre': 'reportes',
        'menu_hijo': 'reporte_productos',
        'productos': productos,
    }

    return render(request, 'tienda/reporte_productos.html', context)