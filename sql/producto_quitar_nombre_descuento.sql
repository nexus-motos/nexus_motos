-- Se eliminan tbl_producto.prod_nombre y tbl_producto.prod_porcenta_dcto.
--  * El nombre que se muestra ahora se arma como TIPO MARCA MODELO (propiedad TblProducto.prod_nombre).
--  * El descuento por producto ya no existe (la venta parte con descuento 0).
--
-- Ejecutar ANTES de publicar el código nuevo: prod_nombre era NOT NULL sin valor por defecto, así que
-- el alta de artículos nuevo (que ya no lo envía) fallaría mientras la columna exista.
-- El código ANTERIOR deja de funcionar en cuanto se eliminan las columnas (lo lee y lo escribe).
-- Y /app/api/productos/ sigue devolviendo ambas claves (nombre armado y descuento 0) para la app móvil.
--
-- DROP COLUMN no se puede deshacer: haz ANTES el dump de la tabla (conserva nombres y descuentos):
--   mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
ALTER TABLE tbl_producto
    DROP COLUMN prod_nombre,
    DROP COLUMN prod_porcenta_dcto;

-- Verificación (no debe aparecer ninguna de las dos columnas)
SHOW COLUMNS FROM tbl_producto LIKE 'prod_nombre';
SHOW COLUMNS FROM tbl_producto LIKE 'prod_porcenta_dcto';
