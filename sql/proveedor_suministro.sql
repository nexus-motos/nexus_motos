-- tbl_proveedor: renombra proveedor_tipo -> proveedor_suministro (tipo de suministro del proveedor).
-- Solo cambia el nombre; tipo y datos se mantienen (VARCHAR(255) NULL).
--
-- DEPENDE de sql/proveedor_estado_tipo.sql: ese script renombra proveedor_categoria -> proveedor_tipo.
--  * Si producción AUN tiene proveedor_categoria: ejecutar primero proveedor_estado_tipo.sql y luego este.
--  * Si producción ya tiene proveedor_tipo: ejecutar solo este.
--  Verificar antes:  SHOW COLUMNS FROM tbl_proveedor LIKE 'proveedor_%';
--
-- PRODUCCION: el renombre rompe el código anterior (usa proveedor_tipo); ejecutar justo antes/junto con el despliegue.
-- Dump previo sugerido: mysqldump ... tbl_proveedor > backups/tbl_proveedor_<timestamp>.sql
ALTER TABLE tbl_proveedor
    CHANGE COLUMN proveedor_tipo proveedor_suministro VARCHAR(255) NULL;

-- Verificación
SHOW COLUMNS FROM tbl_proveedor LIKE 'proveedor_suministro';
SELECT proveedor_id, proveedor_nombre, proveedor_suministro FROM tbl_proveedor;
