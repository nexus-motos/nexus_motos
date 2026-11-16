"""Procesamiento de las imágenes que se guardan en MySQL: banners del carrusel (tbl_imagen, Configuración → Imágenes) y fotos de
producto (tbl_producto_imagen). El `tipo` es 'CARRUSEL' o 'PRODUCTO'.

Se valida que sea una imagen real, se endereza según EXIF, se recorta/redimensiona según el uso y se guarda en WebP.
"""
import hashlib
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024                       # tamaño máximo del archivo subido
FORMATOS_PERMITIDOS = {'JPEG', 'PNG', 'WEBP'}
CALIDAD_WEBP = 80
CALIDAD_MINIMA = 50
MAX_KB_CARRUSEL = 300                             # peso objetivo de un banner (baja la calidad si hace falta)
MAX_KB_PRODUCTO = 250
MAX_KB_COMPROBANTE = 400
MAX_PIXELES = 40_000_000                          # evita "bombas" de descompresión (fotos absurdamente grandes)

# Medidas por uso. CARRUSEL: se recorta al centro hasta llenar exactamente el tamaño. PRODUCTO: se reduce sin deformar.
CARRUSEL_TAMANO = (1920, 560)                     # proporción 24:7 (la del carrusel del inicio, ver .carrusel img en inicio.css)
PRODUCTO_TAMANO = (1000, 1000)
PRODUCTO_MINIATURA = (400, 400)
COMPROBANTE_TAMANO = (1800, 1800)                 # lado mayor máximo: una captura de celular (1080 x 2400) queda legible

RESOLUCION_RECOMENDADA = {
    'CARRUSEL': '1920 x 560 px (proporción 24:7), JPG, PNG o WebP, hasta 5 MB. '
                'Deja lo importante en el centro: en el celular se recortan los lados.',
}


class ImagenInvalida(Exception):
    """El archivo no se puede usar; el mensaje se muestra tal cual al administrador."""


def _a_webp(imagen, max_kb=None):
    """WebP de la imagen. Con `max_kb`, baja la calidad por pasos (hasta CALIDAD_MINIMA) hasta que pese menos de ese tamaño."""
    calidad = CALIDAD_WEBP
    while True:
        salida = BytesIO()
        imagen.save(salida, 'WEBP', quality=calidad, method=4)
        if max_kb is None or salida.tell() <= max_kb * 1024 or calidad <= CALIDAD_MINIMA:
            return salida.getvalue()
        calidad -= 10


def procesar_imagen(archivo, tipo):
    """Procesa la imagen subida para el `tipo` (CARRUSEL | PRODUCTO | COMPROBANTE).

    Devuelve un dict con `datos`, `miniatura` (PRODUCTO y COMPROBANTE; None en CARRUSEL), `mime` y `hash` (MD5 de `datos`).
    COMPROBANTE (voucher de transferencia o de pago de cuota) no se recorta y conserva más resolución, para que el texto siga legible.
    Lanza ImagenInvalida si el archivo es demasiado grande o no es una imagen JPG/PNG/WebP.
    """
    if tipo not in ('CARRUSEL', 'PRODUCTO', 'COMPROBANTE'):
        raise ValueError(f'Tipo de imagen desconocido: {tipo}')
    if archivo.size > MAX_BYTES:
        raise ImagenInvalida(f'La imagen pesa {archivo.size / 1024 / 1024:.1f} MB; el máximo es {MAX_BYTES // 1024 // 1024} MB.')

    try:
        archivo.seek(0)
        verificada = Image.open(archivo)
        formato = verificada.format
        verificada.verify()           # detecta archivos corruptos o que solo fingen ser una imagen
        archivo.seek(0)
        imagen = Image.open(archivo)
        if imagen.width * imagen.height > MAX_PIXELES:
            raise ImagenInvalida('La imagen tiene demasiados píxeles; reduce su resolución antes de subirla.')
        imagen.load()
    except ImagenInvalida:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ImagenInvalida('El archivo no es una imagen válida. Usa JPG, PNG o WebP.')
    if formato not in FORMATOS_PERMITIDOS:
        raise ImagenInvalida('Formato no permitido. Usa JPG, PNG o WebP.')

    imagen = ImageOps.exif_transpose(imagen)
    # WebP con transparencia no hace falta aquí: se aplana sobre blanco para que los PNG con fondo transparente no se vean negros
    if imagen.mode in ('RGBA', 'LA', 'P'):
        imagen = imagen.convert('RGBA')
        fondo = Image.new('RGB', imagen.size, (255, 255, 255))
        fondo.paste(imagen, mask=imagen.getchannel('A'))
        imagen = fondo
    else:
        imagen = imagen.convert('RGB')

    miniatura = None
    if tipo == 'CARRUSEL':
        imagen = ImageOps.fit(imagen, CARRUSEL_TAMANO, Image.LANCZOS)
    else:
        imagen.thumbnail(COMPROBANTE_TAMANO if tipo == 'COMPROBANTE' else PRODUCTO_TAMANO, Image.LANCZOS)
        pequena = imagen.copy()
        pequena.thumbnail(PRODUCTO_MINIATURA, Image.LANCZOS)
        miniatura = _a_webp(pequena)

    max_kb = {'CARRUSEL': MAX_KB_CARRUSEL, 'PRODUCTO': MAX_KB_PRODUCTO, 'COMPROBANTE': MAX_KB_COMPROBANTE}[tipo]
    datos = _a_webp(imagen, max_kb)
    return {'datos': datos, 'miniatura': miniatura, 'mime': 'image/webp', 'hash': hashlib.md5(datos).hexdigest()}
