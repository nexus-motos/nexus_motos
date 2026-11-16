-- Separa las imágenes de producto de los banners.
--   * tbl_producto_imagen (FK REAL a tbl_producto): portada (prod_img_principal = 1, una por producto) y galería (0, hasta 5).
--   * tbl_imagen: queda SOLO con los banners del carrusel (se quitan imagen_tipo, imagen_ref_id e imagen_miniatura).
-- Antes tbl_imagen mezclaba CARRUSEL / PORTADA / PRODUCTO con imagen_ref_id sin FK, por eso no se unía con tbl_producto en el diagrama.
--
-- PRODUCCION: ejecutar DESPUÉS de imagenes.sql y ANTES de publicar el código nuevo (el código anterior deja de funcionar al quitar
-- las columnas de tbl_imagen). Dump previo de tbl_imagen y tbl_producto_imagen en backups/.
-- Revisar `SHOW VARIABLES LIKE 'max_allowed_packet'` (>= 16 MB). Aplicar con el cliente `mysql` (no es seguro repetirlo: no es idempotente).

-- Pre-chequeo: tbl_producto_imagen debería estar vacía (la tabla estaba sin uso) y no debe haber fotos de productos inexistentes.
SELECT COUNT(*) AS filas_en_producto_imagen FROM tbl_producto_imagen;
SELECT i.imagen_id, i.imagen_tipo, i.imagen_ref_id AS prod_inexistente
FROM tbl_imagen i LEFT JOIN tbl_producto p ON p.prod_id = i.imagen_ref_id
WHERE i.imagen_tipo IN ('PORTADA', 'PRODUCTO') AND p.prod_id IS NULL;
SELECT imagen_ref_id AS prod_con_mas_de_una_portada, COUNT(*) AS portadas
FROM tbl_imagen WHERE imagen_tipo = 'PORTADA' GROUP BY imagen_ref_id HAVING COUNT(*) > 1;

-- 1) tbl_producto_imagen: columnas de imagen, FK con CASCADE y una sola portada por producto
ALTER TABLE tbl_producto_imagen DROP FOREIGN KEY fk_producto_imagen_prod;

ALTER TABLE tbl_producto_imagen
    ADD COLUMN prod_img_datos LONGBLOB NOT NULL AFTER prod_img_nombre,
    ADD COLUMN prod_img_miniatura MEDIUMBLOB NULL AFTER prod_img_datos,
    ADD COLUMN prod_img_mime VARCHAR(30) NOT NULL DEFAULT 'image/webp' AFTER prod_img_miniatura,
    ADD COLUMN prod_img_hash CHAR(32) NOT NULL DEFAULT '' AFTER prod_img_mime,           -- MD5 de prod_img_datos (ETag)
    ADD COLUMN prod_img_orden INT NOT NULL DEFAULT 0 AFTER prod_img_hash,                -- galería: 1..n; portada: 0
    ADD COLUMN prod_img_estado TINYINT(1) NOT NULL DEFAULT 1 AFTER prod_img_orden,       -- 1 activa, 0 oculta
    ADD COLUMN prod_img_principal TINYINT(1) NOT NULL DEFAULT 0 AFTER prod_img_estado,   -- 1 = foto principal (portada)
    ADD COLUMN prod_img_alt VARCHAR(120) NULL AFTER prod_img_principal,
    ADD COLUMN prod_img_fecha DATETIME NOT NULL DEFAULT (UTC_TIMESTAMP()) AFTER prod_img_alt,
    ADD COLUMN prod_img_portada_uk INT GENERATED ALWAYS AS (IF(prod_img_principal = 1, prod_id, NULL)) VIRTUAL,
    ADD UNIQUE KEY uq_producto_imagen_portada (prod_img_portada_uk),                     -- máximo una portada por producto
    ADD KEY idx_producto_imagen_orden (prod_id, prod_img_principal, prod_img_orden),
    ADD CONSTRAINT fk_producto_imagen_prod FOREIGN KEY (prod_id) REFERENCES tbl_producto (prod_id)
        ON DELETE CASCADE ON UPDATE CASCADE;

-- 2) Copiar portadas y galería desde tbl_imagen
START TRANSACTION;

INSERT INTO tbl_producto_imagen
    (prod_img_nombre, prod_id, prod_img_datos, prod_img_miniatura, prod_img_mime, prod_img_hash,
     prod_img_orden, prod_img_estado, prod_img_principal, prod_img_alt, prod_img_fecha)
SELECT p.prod_imagen, i.imagen_ref_id, i.imagen_datos, i.imagen_miniatura, i.imagen_mime, i.imagen_hash,
       0, i.imagen_estado, 1, i.imagen_alt, i.imagen_fecha
FROM tbl_imagen i JOIN tbl_producto p ON p.prod_id = i.imagen_ref_id
WHERE i.imagen_tipo = 'PORTADA';

INSERT INTO tbl_producto_imagen
    (prod_img_nombre, prod_id, prod_img_datos, prod_img_miniatura, prod_img_mime, prod_img_hash,
     prod_img_orden, prod_img_estado, prod_img_principal, prod_img_alt, prod_img_fecha)
SELECT CONCAT('galeria_', i.imagen_ref_id, '_', i.imagen_orden, '.webp'), i.imagen_ref_id, i.imagen_datos, i.imagen_miniatura,
       i.imagen_mime, i.imagen_hash, i.imagen_orden, i.imagen_estado, 0, i.imagen_alt, i.imagen_fecha
FROM tbl_imagen i JOIN tbl_producto p ON p.prod_id = i.imagen_ref_id
WHERE i.imagen_tipo = 'PRODUCTO';

-- Verificación: origen = destino (las dos columnas de cada fila deben coincidir)
SELECT (SELECT COUNT(*) FROM tbl_imagen WHERE imagen_tipo = 'PORTADA')  AS portadas_origen,
       (SELECT COUNT(*) FROM tbl_producto_imagen WHERE prod_img_principal = 1) AS portadas_destino,
       (SELECT COUNT(*) FROM tbl_imagen WHERE imagen_tipo = 'PRODUCTO') AS galeria_origen,
       (SELECT COUNT(*) FROM tbl_producto_imagen WHERE prod_img_principal = 0) AS galeria_destino;

-- Si no cuadran: ROLLBACK; y revisar. Si cuadran:
COMMIT;

-- 3) tbl_imagen = solo banners del carrusel
START TRANSACTION;
DELETE FROM tbl_imagen WHERE imagen_tipo IN ('PORTADA', 'PRODUCTO');
COMMIT;

ALTER TABLE tbl_imagen
    DROP INDEX idx_imagen_tipo_ref,
    DROP COLUMN imagen_tipo,
    DROP COLUMN imagen_ref_id,
    DROP COLUMN imagen_miniatura,
    ADD KEY idx_imagen_orden (imagen_orden);

-- Verificación final
SHOW COLUMNS FROM tbl_imagen;
SHOW COLUMNS FROM tbl_producto_imagen;
SELECT COUNT(*) AS banners FROM tbl_imagen;
