from decimal import Decimal, ROUND_HALF_UP

MARGEN_MINIMO = Decimal('15')
IGV_FACTOR = Decimal('1.18')
CENT = Decimal('0.01')


def precio_publico(costo, margen):
    """Precio final con IGV para un margen sobre venta (misma fórmula que TblKardex.precio_venta)."""
    costo = Decimal(costo)
    margen = Decimal(margen)
    if margen >= 100:
        return Decimal('0.00')
    return (costo / (1 - margen / 100) * IGV_FACTOR).quantize(CENT, ROUND_HALF_UP)


def margen_precio_redondeado(costo, margen, max_pasos=300):
    """Menor margen (en pasos de 0.01) >= `margen` cuyo precio público tiene
    centavos múltiplo de 10 (.00, .10, .20 ...). Si no hay, devuelve `margen`."""
    margen = Decimal(margen)
    for paso in range(max_pasos + 1):
        candidato = margen + CENT * paso
        if candidato >= 100:
            break
        precio = precio_publico(costo, candidato)
        if precio > 0 and int(precio * 100) % 10 == 0:
            return candidato
    return margen


def aplicar_redondeo_kardex(prod_id):
    """Reaplica el redondeo del precio de venta tras un cambio de costo (entrada o anulación).

    Parte siempre del margen base (el que eligió el usuario), no del ya ajustado, para que
    no suba un poco en cada compra. Si no hay base (kardex recién creado por el SP) usa el actual."""
    from .models import TblKardex
    k = TblKardex.objects.filter(pk=prod_id).first()
    if not k or not k.kardex_precio_vigente or not k.kardex_stock_actual:
        return
    base = k.kardex_margen_base if k.kardex_margen_base is not None else k.kardex_porcentaje_utilidad
    TblKardex.objects.filter(pk=prod_id).update(
        kardex_margen_base=base,
        kardex_porcentaje_utilidad=margen_precio_redondeado(k.kardex_precio_vigente, base),
    )
