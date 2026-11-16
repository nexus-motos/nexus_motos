-- tbl_producto.prod_potencia: de VARCHAR(10) a VARCHAR(40) (admite textos como "12.5 HP @ 8000 rpm").
-- Es solo un ensanchamiento: los datos existentes no cambian. Sigue admitiendo NULL.
--
-- Ejecutar ANTES de publicar el código nuevo (si no, guardar una potencia de más de 10 caracteres falla).
-- Dump previo sugerido: mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
ALTER TABLE tbl_producto
    MODIFY COLUMN prod_potencia VARCHAR(40) NULL;

-- Verificación
SHOW COLUMNS FROM tbl_producto LIKE 'prod_potencia';
