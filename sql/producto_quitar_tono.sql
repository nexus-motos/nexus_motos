-- Se elimina tbl_producto.prod_tono (el "tono" del accesorio). Era redundante con el color: ahora el color es una
-- variante del producto (tbl_producto_variante.prod_var_color).
--
-- Ejecutar ANTES de publicar el código nuevo: el código anterior lee y escribe prod_tono y deja de funcionar al
-- eliminar la columna. /app/api/productos/ sigue devolviendo la clave prod_tono (siempre null) para la app móvil.
--
-- DROP COLUMN no se puede deshacer y los tonos ya registrados se pierden (no se migran a variantes: un tono era
-- texto libre y no una combinación de la lista de colores). Si los necesitas, haz ANTES el dump:
--   mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
-- o consulta qué productos lo tienen:  SELECT prod_id, prod_codigo_interno, prod_tono FROM tbl_producto WHERE prod_tono IS NOT NULL AND prod_tono <> '';
ALTER TABLE tbl_producto
    DROP COLUMN prod_tono;

-- Verificación (no debe aparecer la columna)
SHOW COLUMNS FROM tbl_producto LIKE 'prod_tono';
