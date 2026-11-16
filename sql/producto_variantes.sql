-- Fase 1 del diseño de variantes: lista central de colores, flags en tbl_producto y tbl_producto_talla -> tbl_producto_variante.
--
--  * tbl_color: lista CERRADA de colores (se administra desde Almacén > Colores). Los nombres no se renombran, solo se desactivan.
--  * tbl_producto: prod_usa_color / prod_usa_talla indican qué características usa cada producto
--    (motos: siempre color; accesorios: ninguna, talla, color o color + talla).
--  * tbl_producto_variante (antes tbl_producto_talla): una fila por combinación color/talla de un producto.
--      prod_var_color  VARCHAR(40) NOT NULL DEFAULT ''   ('' = el producto no usa color)
--      prod_var_talla  VARCHAR(10) NOT NULL DEFAULT ''   (XS, S, M, L, XL, XXL; '' = no usa talla)
--      prod_var_codigo VARCHAR(80) UNIQUE                (<codigo_interno>[-<COLOR>][-<TALLA>], p. ej. ACC-0007-ROJO-M)
--      prod_var_stock  INT >= 0                          (contador; lo empezará a mover la Fase 2. Hoy solo lo descuenta la venta online)
--      prod_var_estado                                   (1 = activa; las variantes no se borran, se desactivan)
--      UNIQUE (prod_id, prod_var_color, prod_var_talla)  ('' en vez de NULL para que el único funcione)
--
-- DEPENDE de sql/producto_grupo_tipo_codigo.sql (usa prod_grupo y prod_codigo_interno).
-- PRODUCCION: renombra una tabla y columnas usadas por el catálogo online; ejecutar justo antes de publicar el código nuevo.
-- Dump previo sugerido: mysqldump ... tbl_producto tbl_producto_talla > backups/variantes_<timestamp>.sql
-- Probado en una base temporal con datos de ejemplo (incluida la FK) antes de aplicarlo en local.

-- 1) Lista central de colores (semilla inicial; se amplía desde la pantalla Colores)
CREATE TABLE IF NOT EXISTS tbl_color (
    color_id     INT NOT NULL AUTO_INCREMENT,
    color_nombre VARCHAR(40) NOT NULL,
    color_estado TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (color_id),
    UNIQUE KEY uq_color_nombre (color_nombre)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO tbl_color (color_nombre) VALUES
    ('AMARILLO'), ('AZUL'), ('BLANCO'), ('GRIS'), ('NARANJA'), ('NEGRO'), ('ROJO'), ('VERDE');

-- 2) Qué características usa cada producto
ALTER TABLE tbl_producto
    ADD COLUMN prod_usa_color TINYINT(1) NOT NULL DEFAULT 0 AFTER prod_codigo_interno,
    ADD COLUMN prod_usa_talla TINYINT(1) NOT NULL DEFAULT 0 AFTER prod_usa_color;

UPDATE tbl_producto SET prod_usa_color = 1 WHERE prod_grupo = 'MOTOCICLETA';
UPDATE tbl_producto SET prod_usa_talla = 1 WHERE prod_id IN (SELECT DISTINCT prod_id FROM tbl_producto_talla);

-- 3) tbl_producto_talla -> tbl_producto_variante
RENAME TABLE tbl_producto_talla TO tbl_producto_variante;

ALTER TABLE tbl_producto_variante
    CHANGE COLUMN prod_talla_id     prod_var_id    INT NOT NULL AUTO_INCREMENT,
    CHANGE COLUMN prod_talla_codigo prod_var_talla VARCHAR(10) NOT NULL DEFAULT '',
    CHANGE COLUMN prod_talla_stock  prod_var_stock INT NOT NULL DEFAULT 0,
    ADD COLUMN prod_var_color  VARCHAR(40) NOT NULL DEFAULT '' AFTER prod_id,
    ADD COLUMN prod_var_codigo VARCHAR(80) NULL,
    ADD COLUMN prod_var_estado TINYINT(1) NOT NULL DEFAULT 1,
    ADD UNIQUE KEY uq_producto_variante (prod_id, prod_var_color, prod_var_talla),
    ADD UNIQUE KEY uq_variante_codigo (prod_var_codigo),
    DROP INDEX uq_prod_prod_talla_codigo,
    ADD CONSTRAINT chk_var_stock CHECK (prod_var_stock >= 0);

-- 4) Código de las variantes que ya existan: <codigo_interno>[-<COLOR>][-<TALLA>]
UPDATE tbl_producto_variante v
JOIN tbl_producto p ON p.prod_id = v.prod_id
SET v.prod_var_codigo = CONCAT(
        p.prod_codigo_interno,
        IF(v.prod_var_color = '', '', CONCAT('-', REPLACE(REPLACE(v.prod_var_color, ' ', '_'), '-', '_'))),
        IF(v.prod_var_talla = '', '', CONCAT('-', v.prod_var_talla)))
WHERE v.prod_var_codigo IS NULL;

ALTER TABLE tbl_producto_variante MODIFY COLUMN prod_var_codigo VARCHAR(80) NOT NULL;

-- Verificación
SHOW COLUMNS FROM tbl_producto_variante;
SHOW INDEX FROM tbl_producto_variante;
SELECT v.prod_var_id, v.prod_id, v.prod_var_color, v.prod_var_talla, v.prod_var_codigo, v.prod_var_stock, v.prod_var_estado FROM tbl_producto_variante v ORDER BY 1;
SELECT prod_id, prod_grupo, prod_usa_color, prod_usa_talla FROM tbl_producto ORDER BY prod_id LIMIT 10;
SELECT color_nombre FROM tbl_color ORDER BY 1;
