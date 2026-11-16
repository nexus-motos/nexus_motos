"""Variantes de un producto (Fase 1): combinaciones color / talla.

Reglas (decididas con el usuario):
  * Motos: SIEMPRE color (al menos uno) y nunca talla.
  * Accesorios: ninguna característica, solo talla, solo color o color + talla.
  * Colores y tallas: listas configurables (tbl_opcion, Configuración → Variables); las tallas tienen un orden.
  * Las variantes no se borran: se desactivan (prod_var_estado), y no se puede quitar una con stock.
"""
from django.core.cache import cache
from django.db import connection, transaction

from .models import TblKardex, TblOpcion, TblProductoSerie, TblProductoVariante

# Orden de las tallas en caché (se usa como clave de ordenación en muchos sitios): se borra al agregar o reordenar tallas
CLAVE_ORDEN_TALLAS = 'orden_tallas'


class ErrorVariantes(ValueError):
    """Selección de variantes no válida; el mensaje es legible para el usuario y `campo` dice dónde mostrarlo."""

    def __init__(self, mensaje, campo='var_colores'):
        super().__init__(mensaje)
        self.campo = campo


def mover_variante(tipo, variante_id, cantidad):
    """Suma (ENTRADA) o resta (SALIDA) stock a UNA variante con el SP sp_mover_variante, que valida que exista, que esté activa
    para entradas y que no quede en negativo. Siempre junto a sp_actualizar_kardex y dentro de la misma transacción."""
    with connection.cursor() as cursor:
        cursor.callproc('sp_mover_variante', [tipo, variante_id, cantidad])


def etiqueta_variante(variante):
    """'ROJO / M', 'BLANCO' o 'M' según las características que use la variante."""
    return ' / '.join(x for x in (variante.prod_var_color, variante.prod_var_talla) if x)


def resolver_variante(producto, variante_id, cantidad=None):
    """Variante elegida para una línea de venta/salida/compra.

    - Producto SIN variantes activas: devuelve None (y no admite variante).
    - Producto CON variantes: la variante es obligatoria, debe ser de ese producto y estar activa; con `cantidad`, además debe
      tener stock suficiente. Lanza ErrorVariantes con un mensaje legible si algo no cuadra."""
    activas = TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)
    if not activas.exists():
        if variante_id:
            raise ErrorVariantes(f'{producto.prod_nombre} no maneja variantes.')
        return None
    if not variante_id:
        raise ErrorVariantes(f'Elige la variante (color/talla) de {producto.prod_nombre}.')
    try:
        variante = activas.get(pk=int(variante_id))
    except (TblProductoVariante.DoesNotExist, ValueError, TypeError):
        raise ErrorVariantes(f'La variante elegida para {producto.prod_nombre} no es válida o está inactiva.')
    if cantidad is not None and variante.prod_var_stock < cantidad:
        raise ErrorVariantes(f'Stock insuficiente de {producto.prod_nombre} {etiqueta_variante(variante)}: hay {variante.prod_var_stock}.')
    return variante


def variantes_para_venta(producto_ids=None):
    """{producto_id: [{id, color, talla, etiqueta, codigo, stock}]} de las variantes activas, para los selectores de venta y salida."""
    datos = {}
    qs = TblProductoVariante.objects.filter(prod_var_estado=True)
    if producto_ids is not None:
        qs = qs.filter(prod_id__in=producto_ids)
    for v in qs:
        datos.setdefault(v.prod_id, []).append({
            'id': v.prod_var_id, 'color': v.prod_var_color, 'talla': v.prod_var_talla,
            'etiqueta': etiqueta_variante(v), 'codigo': v.prod_var_codigo, 'stock': v.prod_var_stock,
        })
    for lista in datos.values():
        lista.sort(key=lambda x: (x['color'], orden_talla(x['talla'])))
    return datos


def descontar_stock(producto, variante, cantidad, det_salida, fecha):
    """Saca `cantidad` unidades del stock de una línea de salida (venta de tienda o salida manual), todo en la transacción del llamador:
      - Motos: las series disponibles más antiguas (de ese color si hay variante) pasan a vendidas y quedan ligadas a `det_salida`.
      - Accesorios sin variantes: el stock se valida contra el kardex (no llevan series).
      - Con variante: baja su contador con sp_mover_variante (valida que no quede negativo).
      - Kardex: baja el total del producto con sp_actualizar_kardex.
    Lanza ErrorVariantes con un mensaje legible si no alcanza el stock."""
    nombre = producto.prod_nombre
    if producto.prod_grupo != 'ACCESORIO':
        disponibles = TblProductoSerie.objects.filter(det_entrada__prod=producto, prod_ser_estado=1)
        if variante is not None:
            disponibles = disponibles.filter(prod_var=variante)
        series = list(disponibles.order_by('prod_ser_fecha_sit', 'prod_ser_id')[:cantidad])
        if len(series) < cantidad:
            raise ErrorVariantes(f'Stock insuficiente de {nombre}: hay {len(series)} unidad(es) con serie disponible.')
        for serie in series:
            serie.prod_ser_estado = 2
            serie.prod_ser_fecha_sit = fecha
            serie.det_salida = det_salida
            serie.save()
    elif variante is None:
        kardex = TblKardex.objects.filter(prod=producto).first()
        if kardex is None or kardex.kardex_stock_actual < cantidad:
            raise ErrorVariantes(f'Stock insuficiente de {nombre}: hay {kardex.kardex_stock_actual if kardex else 0}.')

    if variante is not None:
        mover_variante('SALIDA', variante.pk, cantidad)

    with connection.cursor() as cursor:
        cursor.callproc('sp_actualizar_kardex', ['SALIDA', producto.pk, 0, 0, cantidad])


def tiene_variantes(producto):
    """True si el producto tiene variantes activas (entonces su stock se lleva por variante)."""
    return TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True).exists()


def resumen_stock(producto):
    """Stock del producto desglosado por variante, para el detalle y la pantalla de distribución.
    Devuelve (variantes activas con su stock, suma por variante, stock del kardex o None). La suma debería igualar al kardex."""
    variantes = sorted(TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True),
                       key=lambda v: (v.prod_var_color, orden_talla(v.prod_var_talla)))
    suma = sum(v.prod_var_stock for v in variantes)
    kardex = TblKardex.objects.filter(prod=producto).first()
    return variantes, suma, (kardex.kardex_stock_actual if kardex else None)


def _orden_tallas():
    """{talla: posición} de todas las tallas (también las inactivas, que pueden seguir en productos)."""
    return cache.get_or_set(
        CLAVE_ORDEN_TALLAS,
        lambda: {nombre: i for i, nombre in enumerate(TblOpcion.nombres(TblOpcion.TALLA, solo_activas=False))},
        60,
    )


def orden_talla(talla):
    """Clave para ordenar tallas según la lista configurable; las desconocidas van al final."""
    orden = _orden_tallas()
    return orden.get(talla, len(orden))


def tallas_disponibles(producto=None):
    """Tallas elegibles, en su orden: las activas de la lista + las que el producto ya usa (aunque se hayan desactivado)."""
    nombres = set(TblOpcion.nombres(TblOpcion.TALLA))
    if producto is not None and producto.pk:
        nombres |= set(TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)
                       .exclude(prod_var_talla='').values_list('prod_var_talla', flat=True))
    return sorted(nombres, key=orden_talla)


def combinaciones(usa_color, usa_talla, colores, tallas):
    """Combinaciones (color, talla) que corresponden a la selección. Sin características -> sin variantes.
    '' representa una característica que el producto no usa."""
    if not (usa_color or usa_talla):
        return []
    lista_colores = sorted(set(colores)) if usa_color else ['']
    lista_tallas = sorted(set(tallas), key=orden_talla) if usa_talla else ['']
    return [(c, t) for c in lista_colores for t in lista_tallas]


def colores_disponibles(producto=None):
    """Nombres de colores elegibles: los activos de la lista central + los que el producto ya usa (aunque se hayan desactivado)."""
    nombres = set(TblOpcion.nombres(TblOpcion.COLOR))
    if producto is not None and producto.pk:
        nombres |= set(TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)
                       .exclude(prod_var_color='').values_list('prod_var_color', flat=True))
    return sorted(nombres)


def seleccion_actual(producto):
    """(colores, tallas) de las variantes activas del producto, para precargar el formulario."""
    activas = TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True)
    colores = sorted({v.prod_var_color for v in activas if v.prod_var_color})
    tallas = sorted({v.prod_var_talla for v in activas if v.prod_var_talla}, key=orden_talla)
    return colores, tallas


def validar_seleccion(grupo, usa_color, usa_talla, colores, tallas, producto=None):
    """Devuelve (usa_color, usa_talla) ya normalizados, o lanza ErrorVariantes con el motivo."""
    if grupo == 'MOTOCICLETA':
        usa_color, usa_talla = True, False
        if not colores:
            raise ErrorVariantes('Toda motocicleta lleva color: marca al menos un color.')
    elif grupo == 'ACCESORIO':
        # Todo accesorio lleva color; la talla es opcional
        usa_color = True
        if not colores:
            raise ErrorVariantes('Todo accesorio lleva color: marca al menos un color.')
        if usa_talla and not tallas:
            raise ErrorVariantes('Marca al menos una talla, o desmarca "Talla".', campo='var_tallas')
    else:
        usa_color = usa_talla = False

    validos = set(colores_disponibles(producto))
    for color in colores if usa_color else []:
        if color not in validos:
            raise ErrorVariantes(f'El color "{color}" no está en la lista de colores activos.')
    tallas_validas = set(tallas_disponibles(producto))
    for talla in tallas if usa_talla else []:
        if talla not in tallas_validas:
            raise ErrorVariantes(f'La talla "{talla}" no está en la lista de tallas activas.', campo='var_tallas')

    if producto is not None and producto.pk:
        deseadas = set(combinaciones(usa_color, usa_talla, colores, tallas))
        con_stock = [v.prod_var_codigo for v in TblProductoVariante.objects.filter(prod=producto, prod_var_estado=True, prod_var_stock__gt=0)
                     if (v.prod_var_color, v.prod_var_talla) not in deseadas]
        if con_stock:
            raise ErrorVariantes(f'No se pueden quitar variantes con stock: {", ".join(con_stock)}.')
    return usa_color, usa_talla


@transaction.atomic
def sincronizar_variantes(producto, colores, tallas):
    """Deja activas exactamente las combinaciones de la selección: crea las que faltan, reactiva las desactivadas y
    desactiva las que sobran (nunca borra). Usa los flags prod_usa_color / prod_usa_talla del producto, que ya deben estar guardados."""
    deseadas = combinaciones(producto.prod_usa_color, producto.prod_usa_talla, colores, tallas)
    existentes = {(v.prod_var_color, v.prod_var_talla): v for v in TblProductoVariante.objects.filter(prod=producto)}

    for clave, variante in existentes.items():
        if clave not in deseadas and variante.prod_var_estado:
            if variante.prod_var_stock > 0:
                raise ErrorVariantes(f'No se puede quitar {variante.prod_var_codigo}: tiene stock.')
            variante.prod_var_estado = False
            variante.save(update_fields=['prod_var_estado'])

    for color, talla in deseadas:
        variante = existentes.get((color, talla))
        if variante is None:
            TblProductoVariante.objects.create(prod=producto, prod_var_color=color, prod_var_talla=talla)
        elif not variante.prod_var_estado:
            variante.prod_var_estado = True
            variante.save(update_fields=['prod_var_estado'])
