"""Detecta pagos APROBADOS en Mercado Pago que no tienen venta registrada (cliente que pagó y no volvió al sitio).

Uso (solo lectura: no registra ni modifica nada):
    venv/bin/python manage.py conciliar_pagos_mp               # últimos 7 días
    venv/bin/python manage.py conciliar_pagos_mp --dias 30
    venv/bin/python manage.py conciliar_pagos_mp --desde 2026-11-20

IMPORTANTE: compara contra la BD a la que apunte la configuración. Para revisar PRODUCCIÓN, ejecútalo SIN `source local.env`
(así usa la BD de producción) y con las claves reales de Mercado Pago en MP_ACCESS_TOKEN.

Cada venta online guarda el N° de pago en tbl_venta.venta_pago_id (sql/venta_pago_mp.sql). Un pago aprobado cuyo N° no esté
ahí es un cobro sin venta: se resuelve devolviendo el pago desde el panel de Mercado Pago o registrando la venta a mano.
Los pagos sin `external_reference` son anteriores al control de pagos (o no vienen de la tienda): se separan para no confundir.
"""
import datetime

import mercadopago
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from tienda.models import TblVenta


class Command(BaseCommand):
    help = 'Lista los pagos aprobados de Mercado Pago que no tienen venta registrada (solo lectura).'

    def add_arguments(self, parser):
        parser.add_argument('--dias', type=int, default=7, help='Cuántos días atrás revisar (por defecto 7).')
        parser.add_argument('--desde', help='Fecha de inicio YYYY-MM-DD (hora de Lima); reemplaza a --dias.')

    def handle(self, *args, **opciones):
        if opciones['desde']:
            try:
                datetime.date.fromisoformat(opciones['desde'])
            except ValueError:
                raise CommandError('--desde debe tener el formato YYYY-MM-DD.')
            inicio = f"{opciones['desde']}T00:00:00.000-05:00"   # Lima = UTC-5, sin horario de verano
        else:
            inicio = f"NOW-{max(opciones['dias'], 1)}DAYS"

        sdk = mercadopago.SDK(settings.MP_ACCESS_TOKEN)
        pagos, offset = [], 0
        while True:
            r = sdk.payment().search({
                'status': 'approved', 'range': 'date_approved', 'begin_date': inicio, 'end_date': 'NOW',
                'sort': 'date_approved', 'criteria': 'desc', 'limit': 100, 'offset': offset,
            })
            if r.get('status') != 200:
                raise CommandError(f"Mercado Pago respondió HTTP {r.get('status')}: {r.get('response')}")
            lote = r['response'].get('results', [])
            pagos.extend(lote)
            offset += len(lote)
            if not lote or offset >= r['response'].get('paging', {}).get('total', 0):
                break

        registrados = set(TblVenta.objects.exclude(venta_pago_id__isnull=True).values_list('venta_pago_id', flat=True))
        con_venta = [p for p in pagos if str(p['id']) in registrados]
        sin_venta = [p for p in pagos if str(p['id']) not in registrados]
        con_ref = [p for p in sin_venta if p.get('external_reference')]
        sin_ref = [p for p in sin_venta if not p.get('external_reference')]

        def linea(p):
            fecha = timezone.localtime(datetime.datetime.fromisoformat(p['date_approved'])).strftime('%d/%m/%Y %H:%M')
            fee = sum(f.get('amount', 0) for f in p.get('fee_details', []))
            correo = (p.get('payer') or {}).get('email') or '-'
            return (f"  pago {p['id']} | {fecha} | S/ {p.get('transaction_amount')} | comisión {fee:.2f} | "
                    f"{correo} | ref {p.get('external_reference') or '-'}")

        self.stdout.write(f"Pagos aprobados revisados: {len(pagos)} | con venta: {len(con_venta)} | SIN venta: {len(sin_venta)}")
        if con_ref:
            self.stdout.write(self.style.ERROR(f"\nCobrados SIN venta ({len(con_ref)}), revisar:"))
            for p in con_ref:
                self.stdout.write(linea(p))
            self.stdout.write("  -> Devolver el pago desde el panel de Mercado Pago o registrar la venta a mano.")
        if sin_ref:
            self.stdout.write(self.style.WARNING(f"\nSin referencia de la tienda ({len(sin_ref)}): anteriores al control de pagos o de otro origen:"))
            for p in sin_ref:
                self.stdout.write(linea(p))
        if not sin_venta:
            self.stdout.write(self.style.SUCCESS("Todos los pagos aprobados tienen su venta."))
