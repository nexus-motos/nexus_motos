from django.conf import settings

from tienda.models import TblProductoSerie

# Alto (en unidades de xhtml2pdf) que ocupa la tabla de productos: ~30% de la página A4.
ALTURA_TABLA_PRODUCTOS = 275
ALTURA_ENCABEZADO_TABLA = 28
ALTURA_LINEA = 15
ALTURA_PADDING_FILA = 10


def ruta_logo_pdf():
    """Ruta absoluta del logo; xhtml2pdf necesita una ruta de archivo, no una URL /static/."""
    return str(settings.BASE_DIR / 'staticfiles' / 'assets' / 'img' / 'logos' / 'Nexus_2.png')


def preparar_detalle_pdf(venta, detalle_venta):
    """
    Adjunta a cada item de la venta sus series (tbl_producto_serie vía salida de la venta)
    y calcula el alto de relleno para que la tabla de productos ocupe ~30% de la página.
    Devuelve (lista_de_items, relleno_altura).
    """
    items = list(detalle_venta)
    ocupado = ALTURA_ENCABEZADO_TABLA

    for item in items:
        series = TblProductoSerie.objects.filter(
            det_salida__salida__venta=venta,
            det_salida__prod=item.prod,
        )
        if item.prod_var_id:
            # Una moto vendida en dos colores son dos líneas: cada una lista solo las series de su color
            series = series.filter(det_salida__prod_var_id=item.prod_var_id)
        item.series_texto = ', '.join(series.order_by('prod_ser_id').values_list('prod_ser_nro_chasis', flat=True))

        # Variante de la línea (color / talla), si el producto las maneja
        partes = []
        if item.prod_var_id:
            if item.prod_var.prod_var_color:
                partes.append(f'COLOR: {item.prod_var.prod_var_color}')
            if item.prod_var.prod_var_talla:
                partes.append(f'TALLA: {item.prod_var.prod_var_talla}')
        item.variante_texto = ', '.join(partes)

        prod = item.prod
        lineas = 1  # código marca modelo categoría
        lineas += bool(item.series_texto)
        lineas += bool(item.variante_texto)
        lineas += bool(prod.prod_cilindrada)
        lineas += bool(prod.prod_aniofabricacion)
        ocupado += lineas * ALTURA_LINEA + ALTURA_PADDING_FILA

    return items, max(0, ALTURA_TABLA_PRODUCTOS - ocupado)
