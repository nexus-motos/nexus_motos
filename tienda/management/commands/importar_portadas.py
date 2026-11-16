"""Importa a MySQL (tbl_producto_imagen, prod_img_principal = 1) la foto principal de cada producto que aún está como archivo en staticfiles/tienda/img.

Uso (local, con `source local.env`; en producción, con las variables de la BD de producción):
    venv/bin/python manage.py importar_portadas            # importa las que faltan
    venv/bin/python manage.py importar_portadas --dry-run  # solo muestra qué haría
    venv/bin/python manage.py importar_portadas --forzar   # vuelve a importar también las que ya están en MySQL

Es idempotente: un producto con portada en MySQL se omite (salvo --forzar). No borra ni modifica los archivos de staticfiles/
ni la columna prod_imagen: son el respaldo (y lo que lee la app móvil).
"""
import os

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from tienda.imagenes import ImagenInvalida, procesar_imagen
from tienda.models import TblProducto, TblProductoImagen


class Command(BaseCommand):
    help = 'Importa las fotos principales de staticfiles/tienda/img a tbl_producto_imagen (portada).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Solo muestra qué se importaría.')
        parser.add_argument('--forzar', action='store_true', help='Reimporta también los productos que ya tienen portada en MySQL.')

    def handle(self, *args, **opciones):
        carpeta = os.path.join(settings.BASE_DIR, 'staticfiles', 'tienda', 'img')
        con_portada = set(TblProductoImagen.objects.filter(prod_img_principal=True).values_list('prod_id', flat=True))
        importadas = omitidas = sin_archivo = fallidas = 0

        for producto in TblProducto.objects.order_by('prod_id'):
            etiqueta = f'#{producto.pk} {producto.prod_codigo_interno}'
            if producto.pk in con_portada and not opciones['forzar']:
                omitidas += 1
                self.stdout.write(f'  = {etiqueta}: ya tiene portada en MySQL')
                continue
            ruta = os.path.join(carpeta, producto.prod_imagen or '')
            if not producto.prod_imagen or not os.path.isfile(ruta):
                sin_archivo += 1
                self.stdout.write(self.style.WARNING(f'  ! {etiqueta}: no existe el archivo "{producto.prod_imagen}"'))
                continue
            try:
                with open(ruta, 'rb') as archivo:
                    procesada = procesar_imagen(File(archivo), 'PRODUCTO')
            except ImagenInvalida as e:
                fallidas += 1
                self.stdout.write(self.style.ERROR(f'  x {etiqueta}: {producto.prod_imagen}: {e}'))
                continue

            antes = os.path.getsize(ruta) // 1024
            despues = len(procesada['datos']) // 1024
            if opciones['dry_run']:
                self.stdout.write(f'  + {etiqueta}: {producto.prod_imagen} ({antes} KB -> {despues} KB) [dry-run]')
            else:
                with transaction.atomic():
                    TblProductoImagen.objects.filter(prod_id=producto.pk, prod_img_principal=True).delete()
                    TblProductoImagen.objects.create(
                        prod=producto, prod_img_nombre=producto.prod_imagen[:255], prod_img_datos=procesada['datos'],
                        prod_img_miniatura=procesada['miniatura'], prod_img_mime=procesada['mime'], prod_img_hash=procesada['hash'],
                        prod_img_orden=0, prod_img_estado=True, prod_img_principal=True, prod_img_alt=producto.prod_nombre[:120],
                    )
                self.stdout.write(self.style.SUCCESS(f'  + {etiqueta}: {producto.prod_imagen} ({antes} KB -> {despues} KB)'))
            importadas += 1

        self.stdout.write(f'\nImportadas: {importadas} | ya en MySQL: {omitidas} | sin archivo: {sin_archivo} | con error: {fallidas}')
