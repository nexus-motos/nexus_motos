-- Imágenes administrables guardadas en MySQL (Configuración → Imágenes). Una sola tabla para dos usos:
--   * CARRUSEL: banners del carrusel de la página de inicio del catálogo (imagen_ref_id = NULL).
--   * PRODUCTO: varias fotos por producto para su detalle (imagen_ref_id = tbl_producto.prod_id). La pantalla de productos es una
--               fase posterior; la tabla ya queda lista (con miniatura para los listados).
--
-- Por qué en MySQL y no en staticfiles/: el disco de Railway se reconstruye en cada despliegue y WhiteNoise no sirve archivos
-- creados después del arranque, así que lo subido desde un panel se perdería o daría 404.
--
-- imagen_datos ya viene procesada (Pillow: recortada/redimensionada y en WebP), unos 100-300 KB. imagen_hash (MD5) es el ETag.
-- imagen_ref_id no lleva FK a propósito: la tabla es genérica (en CARRUSEL queda NULL).
-- Fechas en UTC (la BD guarda UTC; Django convierte). La tabla se crea con la misma COLLATE de tbl_opcion/tbl_producto.
--
-- PRODUCCION: ejecutar ANTES de publicar el código nuevo (el menú Configuración → Imágenes y el inicio leen tbl_imagen).
-- Es una tabla nueva: no toca datos existentes. Dump previo sugerido de toda la BD en backups/.
-- Revisar también `SHOW VARIABLES LIKE 'max_allowed_packet'` en Railway (debe ser >= 16 MB; local: 64 MB).

CREATE TABLE IF NOT EXISTS tbl_imagen (
    imagen_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    imagen_tipo VARCHAR(20) NOT NULL,                  -- CARRUSEL | PRODUCTO
    imagen_ref_id INT NULL,                            -- PRODUCTO: prod_id; CARRUSEL: NULL
    imagen_datos LONGBLOB NOT NULL,                    -- imagen procesada (WebP)
    imagen_miniatura MEDIUMBLOB NULL,                  -- solo PRODUCTO (listados)
    imagen_mime VARCHAR(30) NOT NULL DEFAULT 'image/webp',
    imagen_hash CHAR(32) NOT NULL,                     -- MD5 de imagen_datos (ETag)
    imagen_orden INT NOT NULL DEFAULT 0,               -- 1..n dentro de (tipo, ref)
    imagen_estado TINYINT(1) NOT NULL DEFAULT 1,       -- 1 activa, 0 oculta
    imagen_enlace VARCHAR(255) NULL,                   -- CARRUSEL: a dónde lleva al hacer clic (opcional)
    imagen_alt VARCHAR(120) NULL,                      -- texto alternativo
    imagen_fecha DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    KEY idx_imagen_tipo_ref (imagen_tipo, imagen_ref_id, imagen_orden)
) DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Verificación
SHOW COLUMNS FROM tbl_imagen;
