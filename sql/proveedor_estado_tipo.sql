-- tbl_proveedor: renombra proveedor_categoria -> proveedor_tipo y agrega proveedor_estado (1 = activo, 0 = inactivo).
-- Los proveedores existentes quedan activos (DEFAULT 1).
-- Ejecutar en local (nexus_motos_local) y en producción (Railway).
-- PRODUCCION: el renombre rompe el código anterior; ejecutar justo antes/junto con el despliegue.
-- Dump previo sugerido: mysqldump ... tbl_proveedor > backups/tbl_proveedor_<timestamp>.sql
ALTER TABLE tbl_proveedor
    CHANGE COLUMN proveedor_categoria proveedor_tipo VARCHAR(255) NULL,
    ADD COLUMN proveedor_estado TINYINT(1) NOT NULL DEFAULT 1 AFTER proveedor_fecha;
