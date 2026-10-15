-- Campos adicionales de tbl_proveedor (registro con autocompletado por RUC).
-- Ejecutar en local (nexus_motos_local) y en producción (Railway).
ALTER TABLE tbl_proveedor
    ADD COLUMN proveedor_dpto        VARCHAR(100) NULL AFTER proveedor_direccion,
    ADD COLUMN proveedor_prov        VARCHAR(100) NULL AFTER proveedor_dpto,
    ADD COLUMN proveedor_dsto        VARCHAR(100) NULL AFTER proveedor_prov,
    ADD COLUMN proveedor_contacto    VARCHAR(100) NULL AFTER proveedor_email,
    ADD COLUMN proveedor_cta_bco     TEXT         NULL AFTER proveedor_contacto,
    ADD COLUMN proveedor_categoria   VARCHAR(255) NULL AFTER proveedor_cta_bco,
    ADD COLUMN proveedor_descripcion TEXT         NULL AFTER proveedor_categoria;
