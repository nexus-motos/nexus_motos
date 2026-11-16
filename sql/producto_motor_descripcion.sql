-- tbl_producto.prod_motor: ahora es una breve descripción del motor, no un código corto.
-- Se amplía de VARCHAR(10) a VARCHAR(100). Es solo un ensanchamiento: los datos existentes no cambian.
-- Sigue admitiendo NULL (los accesorios no tienen motor).
--
-- Ejecutar ANTES de publicar el código nuevo (si no, guardar una descripción de más de 10 caracteres falla).
-- Dump previo sugerido: mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
ALTER TABLE tbl_producto
    MODIFY COLUMN prod_motor VARCHAR(100) NULL;

-- Verificación
SHOW COLUMNS FROM tbl_producto LIKE 'prod_motor';
SELECT prod_id, prod_motor FROM tbl_producto WHERE prod_motor IS NOT NULL ORDER BY prod_id LIMIT 5;
