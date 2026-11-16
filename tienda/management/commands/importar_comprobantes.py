"""Importa a MySQL (tbl_comprobante_pago) los comprobantes que aún están como archivo en staticfiles/tienda/img/comprobantes.

Uso (local, con `source local.env`; en producción, con las variables de la BD de producción):
    venv/bin/python manage.py importar_comprobantes            # importa los que faltan
    venv/bin/python manage.py importar_comprobantes --dry-run  # solo muestra qué haría
    venv/bin/python manage.py importar_comprobantes --forzar   # reimporta también los que ya están en MySQL

Lee los nombres de tbl_venta.venta_comprob_transferencia (comprobante de transferencia) y
tbl_det_financiamiento.det_finan_comprob_imagen (pago de cuota). Es idempotente: lo que ya tiene fila se omite (salvo --forzar).
No borra ni modifica los archivos ni los nombres en la BD. Al final lista los archivos de la carpeta que ninguna venta/cuota
usa ("huérfanos": no se importan; decide tú si se descartan).
"""
import os

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from tienda.imagenes import ImagenInvalida, procesar_imagen
from tienda.models import TblComprobantePago, TblDetFinanciamiento, TblVenta


class Command(BaseCommand):
    help = 'Importa los comprobantes de staticfiles/tienda/img/comprobantes a tbl_comprobante_pago.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Solo muestra qué se importaría.')
        parser.add_argument('--forzar', action='store_true', help='Reimporta también los que ya tienen fila en MySQL.')

    def handle(self, *args, **opciones):
        carpeta = os.path.join(settings.BASE_DIR, 'staticfiles', 'tienda', 'img', 'comprobantes')
        ya_venta = set(TblComprobantePago.objects.filter(venta__isnull=False).values_list('venta_id', flat=True))
        ya_cuota = set(TblComprobantePago.objects.filter(det_finan__isnull=False).values_list('det_finan_id', flat=True))
        usados = set()
        cuenta = {'importados': 0, 'omitidos': 0, 'sin_archivo': 0, 'fallidos': 0}

        ventas = TblVenta.objects.exclude(venta_comprob_transferencia__isnull=True).exclude(venta_comprob_transferencia='') \
            .only('venta_id', 'venta_comprob_transferencia').order_by('venta_id')
        cuotas = TblDetFinanciamiento.objects.exclude(det_finan_comprob_imagen__isnull=True).exclude(det_finan_comprob_imagen='') \
            .only('det_finan_id', 'det_finan_comprob_imagen').order_by('det_finan_id')

        trabajos = [(f'venta #{v.venta_id}', v.venta_comprob_transferencia, v.venta_id in ya_venta, {'venta': v}) for v in ventas]
        trabajos += [(f'cuota #{c.det_finan_id}', c.det_finan_comprob_imagen, c.det_finan_id in ya_cuota, {'cuota': c}) for c in cuotas]

        for etiqueta, nombre, ya_esta, destino in trabajos:
            usados.add(nombre)
            if ya_esta and not opciones['forzar']:
                cuenta['omitidos'] += 1
                self.stdout.write(f'  = {etiqueta}: ya está en MySQL')
                continue
            ruta = os.path.join(carpeta, nombre)
            if not os.path.isfile(ruta):
                cuenta['sin_archivo'] += 1
                self.stdout.write(self.style.WARNING(f'  ! {etiqueta}: no existe el archivo "{nombre}"'))
                continue
            try:
                with open(ruta, 'rb') as archivo:
                    procesada = procesar_imagen(File(archivo), 'COMPROBANTE')
            except ImagenInvalida as e:
                cuenta['fallidos'] += 1
                self.stdout.write(self.style.ERROR(f'  x {etiqueta}: {nombre}: {e}'))
                continue

            antes, despues = os.path.getsize(ruta) // 1024, len(procesada['datos']) // 1024
            if opciones['dry_run']:
                self.stdout.write(f'  + {etiqueta}: {nombre} ({antes} KB -> {despues} KB) [dry-run]')
            else:
                with transaction.atomic():
                    TblComprobantePago.guardar(procesada, nombre, **destino)
                self.stdout.write(self.style.SUCCESS(f'  + {etiqueta}: {nombre} ({antes} KB -> {despues} KB)'))
            cuenta['importados'] += 1

        huerfanos = sorted(f for f in os.listdir(carpeta) if os.path.isfile(os.path.join(carpeta, f)) and f not in usados) \
            if os.path.isdir(carpeta) else []
        if huerfanos:
            self.stdout.write(f'\nArchivos de la carpeta que ninguna venta/cuota usa ({len(huerfanos)}, no se importan): ' + ', '.join(huerfanos))
        self.stdout.write(f"\nImportados: {cuenta['importados']} | ya en MySQL: {cuenta['omitidos']} | "
                          f"sin archivo: {cuenta['sin_archivo']} | con error: {cuenta['fallidos']}")
