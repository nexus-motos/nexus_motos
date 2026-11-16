-- Comprobantes de pago en MySQL (en lugar de archivos en staticfiles/tienda/img/comprobantes/).
-- Antes solo se guardaba el NOMBRE del archivo (tbl_venta.venta_comprob_transferencia, tbl_det_financiamiento.det_finan_comprob_imagen)
-- y la imagen vivía en el disco del servidor: en Railway se pierde en cada despliegue y WhiteNoise no sirve archivos nuevos.
--
-- tbl_comprobante_pago: una fila por comprobante, con FK REAL a una de dos tablas (una sola de las dos llena, la otra NULL):
--   * venta_id    -> tbl_venta               comprobante de transferencia de la venta (una por venta)
--   * det_finan_id -> tbl_det_financiamiento comprobante de pago de una cuota (una por cuota)
-- Las columnas antiguas (venta_comprob_transferencia, det_finan_comprob_imagen) se CONSERVAN: guardan el nombre original del archivo
-- (respaldo, y la lógica de "cuota pagada" las usa). Al reemplazar un comprobante se sobrescribe el anterior (UNIQUE por FK).
-- comprobante_datos ya viene procesado (Pillow, WebP, sin recorte). imagen_hash (MD5) es el ETag. Son datos PRIVADOS: se sirven
-- solo con sesión y permiso de ventas (no son públicos como las fotos de producto).
--
-- PRODUCCION: ejecutar ANTES de publicar el código nuevo (tabla nueva, no toca datos; dump previo de tbl_venta y tbl_det_financiamiento).
-- DESPUÉS de publicar, ejecutar una vez `venv/bin/python manage.py importar_comprobantes` (con las variables de la BD de producción;
-- `--dry-run` primero) para llevar a esta tabla los archivos que hoy están en el disco. Revisar `SHOW VARIABLES LIKE 'max_allowed_packet'`
-- (>= 16 MB). Fechas en UTC (la BD guarda UTC; Django convierte).

CREATE TABLE IF NOT EXISTS tbl_comprobante_pago (
    comprobante_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    venta_id INT NULL,
    det_finan_id INT NULL,
    comprobante_nombre VARCHAR(255) NOT NULL,                 -- nombre original del archivo (respaldo)
    comprobante_datos LONGBLOB NOT NULL,                      -- imagen procesada (WebP)
    comprobante_miniatura MEDIUMBLOB NULL,
    comprobante_mime VARCHAR(30) NOT NULL DEFAULT 'image/webp',
    comprobante_hash CHAR(32) NOT NULL,                       -- MD5 de comprobante_datos (ETag)
    comprobante_fecha DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()),
    comprobante_usuario_id INT NULL,                          -- quién lo subió (NULL en los importados)
    UNIQUE KEY uq_comprobante_venta (venta_id),
    UNIQUE KEY uq_comprobante_cuota (det_finan_id),
    KEY idx_comprobante_usuario (comprobante_usuario_id),
    CONSTRAINT fk_comprobante_venta FOREIGN KEY (venta_id) REFERENCES tbl_venta (venta_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_comprobante_cuota FOREIGN KEY (det_finan_id) REFERENCES tbl_det_financiamiento (det_finan_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_comprobante_usuario FOREIGN KEY (comprobante_usuario_id) REFERENCES tbl_usuario (usuario_id)
        ON DELETE SET NULL ON UPDATE CASCADE
    -- "Exactamente una de las dos FK" no se puede declarar con CHECK: MySQL no permite CHECK sobre columnas de una FK con
    -- acciones referenciales (error 3823). Lo garantiza TblComprobantePago.guardar().
) DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Verificación
SHOW CREATE TABLE tbl_comprobante_pago;
