-- Fase 3 del diseño de variantes: ventas y salidas por variante.
--
--  * tbl_det_venta.prod_var_id y tbl_det_salida.prod_var_id: de qué variante (color / talla) fue cada línea vendida o sacada.
--    NULL = producto sin variantes (o líneas anteriores a las variantes). El stock de la variante lo mueve sp_mover_variante
--    junto con sp_actualizar_kardex.
--
-- DEPENDE de sql/producto_variantes.sql y sql/variantes_stock.sql.
-- PRODUCCION: ejecutar justo antes de publicar el código nuevo. Dump previo sugerido:
--   mysqldump ... tbl_det_venta tbl_det_salida > backups/variantes_ventas_<timestamp>.sql

ALTER TABLE tbl_det_venta
    ADD COLUMN prod_var_id INT NULL,
    ADD KEY idx_det_venta_variante (prod_var_id),
    ADD CONSTRAINT fk_det_venta_variante FOREIGN KEY (prod_var_id) REFERENCES tbl_producto_variante (prod_var_id);

ALTER TABLE tbl_det_salida
    ADD COLUMN prod_var_id INT NULL,
    ADD KEY idx_det_salida_variante (prod_var_id),
    ADD CONSTRAINT fk_det_salida_variante FOREIGN KEY (prod_var_id) REFERENCES tbl_producto_variante (prod_var_id);

-- Verificación
SHOW COLUMNS FROM tbl_det_venta LIKE 'prod_var_id';
SHOW COLUMNS FROM tbl_det_salida LIKE 'prod_var_id';
