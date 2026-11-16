-- Ficha técnica del accesorio resumida: solo se conservan prod_tipo, prod_certificacion y prod_material.
-- Se eliminan de tbl_producto: prod_visor, prod_calota_externa, prod_calota_interna, prod_ventilacion,
-- prod_almohadilla, prod_hebilla, prod_proteccion, prod_cierre y prod_medidas.
--
-- Ejecutar ANTES de publicar el código nuevo: el código anterior lee y escribe estas columnas y deja de
-- funcionar al eliminarlas. /app/api/productos/ sigue devolviendo las 9 claves (siempre null) para la app móvil.
--
-- DROP COLUMN no se puede deshacer y los valores registrados se pierden. ANTES:
--   1) dump:  mysqldump ... tbl_producto > backups/tbl_producto_<timestamp>.sql
--   2) ver cuántos productos tienen datos en esas columnas:
--      SELECT COUNT(*) FROM tbl_producto
--       WHERE COALESCE(prod_visor, prod_calota_externa, prod_calota_interna, prod_ventilacion, prod_almohadilla,
--                      prod_hebilla, prod_proteccion, prod_cierre, prod_medidas) IS NOT NULL;
ALTER TABLE tbl_producto
    DROP COLUMN prod_visor,
    DROP COLUMN prod_calota_externa,
    DROP COLUMN prod_calota_interna,
    DROP COLUMN prod_ventilacion,
    DROP COLUMN prod_almohadilla,
    DROP COLUMN prod_hebilla,
    DROP COLUMN prod_proteccion,
    DROP COLUMN prod_cierre,
    DROP COLUMN prod_medidas;

-- Verificación (deben quedar prod_tipo, prod_certificacion y prod_material, y ninguna de las 9 eliminadas)
SHOW COLUMNS FROM tbl_producto LIKE 'prod_%';
