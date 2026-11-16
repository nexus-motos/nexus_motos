-- tbl_producto: renombres y código interno automático (Fase 0 del diseño de variantes).
--
--   prod_tipo   -> prod_grupo   (MOTOCICLETA / ACCESORIO)
--   prod_codigo -> prod_tipo    (MOTOCICLETA / CASCO / GUANTE / CAJUELA / OTROS)
--   NUEVO prod_codigo_interno   (único, automático: MOT-0001, ACC-0001; PRD-nnnn si el grupo no es ninguno de los dos)
--   NUEVA tbl_secuencia_codigo  (último número usado por prefijo; la app la lee con SELECT ... FOR UPDATE)
--
-- PRODUCCION: el renombre ROMPE el código anterior y cambia el contenido de prod_tipo en /app/api/productos/
-- (el serializer nuevo conserva las claves antiguas para la app móvil). Ejecutar justo antes de publicar el código nuevo.
-- Dump previo sugerido: mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
-- Probado en local sobre una copia de la tabla antes de aplicarlo.

-- 1) Secuencias del código interno
CREATE TABLE IF NOT EXISTS tbl_secuencia_codigo (
    prefijo VARCHAR(10) NOT NULL,
    ultimo  INT NOT NULL DEFAULT 0,
    PRIMARY KEY (prefijo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2) Renombres + columna nueva, en UNA sola sentencia (un nombre pasa a ser el de otra columna)
ALTER TABLE tbl_producto
    CHANGE COLUMN prod_tipo   prod_grupo VARCHAR(45) NOT NULL,
    CHANGE COLUMN prod_codigo prod_tipo  VARCHAR(45) NOT NULL,
    ADD COLUMN prod_codigo_interno VARCHAR(30) NULL AFTER prod_tipo,
    ADD UNIQUE KEY uq_producto_codigo_interno (prod_codigo_interno);

-- 3) Códigos para los productos que ya existan (orden de prod_id dentro de cada prefijo)
UPDATE tbl_producto p
JOIN (
    SELECT prod_id,
           CASE prod_grupo WHEN 'MOTOCICLETA' THEN 'MOT' WHEN 'ACCESORIO' THEN 'ACC' ELSE 'PRD' END AS pref,
           ROW_NUMBER() OVER (
               PARTITION BY CASE prod_grupo WHEN 'MOTOCICLETA' THEN 'MOT' WHEN 'ACCESORIO' THEN 'ACC' ELSE 'PRD' END
               ORDER BY prod_id
           ) AS n
    FROM tbl_producto
    WHERE prod_codigo_interno IS NULL
) x ON x.prod_id = p.prod_id
SET p.prod_codigo_interno = CONCAT(x.pref, '-', LPAD(x.n, 4, '0'));

-- 4) Las secuencias parten del mayor número ya usado por prefijo
INSERT INTO tbl_secuencia_codigo (prefijo, ultimo)
SELECT SUBSTRING_INDEX(prod_codigo_interno, '-', 1),
       MAX(CAST(SUBSTRING_INDEX(prod_codigo_interno, '-', -1) AS UNSIGNED))
FROM tbl_producto
WHERE prod_codigo_interno IS NOT NULL
GROUP BY SUBSTRING_INDEX(prod_codigo_interno, '-', 1)
ON DUPLICATE KEY UPDATE ultimo = GREATEST(ultimo, VALUES(ultimo));

-- 5) Ya con todos los códigos asignados, pasa a obligatorio (falla si quedó alguno en NULL)
ALTER TABLE tbl_producto MODIFY COLUMN prod_codigo_interno VARCHAR(30) NOT NULL;

-- Verificación
SHOW COLUMNS FROM tbl_producto WHERE Field IN ('prod_grupo', 'prod_tipo', 'prod_codigo', 'prod_codigo_interno');
SELECT prod_id, prod_grupo, prod_tipo, prod_codigo_interno FROM tbl_producto ORDER BY prod_id LIMIT 10;
SELECT * FROM tbl_secuencia_codigo;
