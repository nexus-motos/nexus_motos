"""Permisos del personal por cargo: única fuente de verdad (menú, plantillas y vistas).

El permiso lo decide el CARGO del usuario (tbl_cargo), no su "tipo de usuario". Los ids son fijos (los crea sql/cargo_compras.sql
para Compras); un cargo que no figure en ningún permiso (p. ej. Sin_cargo, de los clientes) no entra a ninguna pantalla interna.

  Administrador: todo.
  Compras:       proveedores, ingresos, reportes (todos), costos; Almacén solo en consulta.
  Almacenero:    artículos y salidas; reportes de movimientos y series; no ve costos.
  Vendedor:      clientes y ventas; no ve costos.

Uso:
  * Vistas:      @requiere('compras')   (login + no ser cliente + que el cargo tenga el permiso; si no, 403)
  * Plantillas:  {% if perm.compras %}  (context processor `contexto`, registrado en settings.TEMPLATES)
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden

ADMIN, ALMACEN, VENTAS, COMPRAS = 1, 2, 3, 5

PERMISOS = {
    # Pantallas
    'dashboard':           {ADMIN, COMPRAS, ALMACEN, VENTAS},
    'compras':             {ADMIN, COMPRAS},                 # proveedores e ingresos
    'almacen_ver':         {ADMIN, COMPRAS, ALMACEN},        # artículos y salidas en consulta
    'almacen_editar':      {ADMIN, ALMACEN},                 # crear/editar artículos, cambiar su estado, registrar salidas
    'ventas':              {ADMIN, VENTAS},                  # clientes y ventas
    'reportes':            {ADMIN, COMPRAS, ALMACEN},        # entrada a Reportes (cada cargo ve solo sus tarjetas)
    'reporte_movimientos': {ADMIN, COMPRAS, ALMACEN},
    'reporte_series':      {ADMIN, COMPRAS, ALMACEN},
    'reporte_costos':      {ADMIN, COMPRAS},                 # historial de precios, compras, salidas y precio de productos
    'configuracion':       {ADMIN},                          # usuarios, variables y listas
    # Datos
    'ver_costos':          {ADMIN, COMPRAS},                 # costo neto, margen y utilidad
}


def puede(usuario, permiso):
    """True si el cargo del usuario tiene el permiso."""
    return bool(usuario and usuario.is_authenticated and usuario.cargo_id in PERMISOS[permiso])


def requiere(permiso):
    """Decorador de vistas: exige sesión, que no sea un cliente y que su cargo tenga el permiso (403 si no)."""
    if permiso not in PERMISOS:
        raise KeyError(f'Permiso desconocido: {permiso}')

    def decorador(vista):
        @login_required
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            usuario = request.user
            es_cliente = usuario.tipo_usuario.tipo_usuario_descrip.lower() == 'cliente'
            if es_cliente or not puede(usuario, permiso):
                return HttpResponseForbidden("Acceso no autorizado.")
            return vista(request, *args, **kwargs)
        return envuelta
    return decorador


def contexto(request):
    """Context processor: `perm.<permiso>` en todas las plantillas."""
    usuario = getattr(request, 'user', None)
    return {'perm': {nombre: puede(usuario, nombre) for nombre in PERMISOS}}
