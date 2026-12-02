-- Venta online con Mercado Pago: id del pago (una venta por pago) y comision real.
--   venta_pago_id        ID del pago de Mercado Pago (UNICO: un mismo pago no puede registrar dos ventas).
--                        NULL en ventas de tienda y en las ventas online anteriores.
--   venta_comision       comision de Mercado Pago SIN IGV (la utilidad neta resta este monto).
--   venta_comision_igv   IGV de esa comision (credito fiscal: NO reduce la utilidad).
-- Mercado Pago informa la comision CON IGV: sin IGV = monto / 1.18; IGV = monto - monto / 1.18.
-- Ejecutar ANTES de publicar (el modelo ya incluye las columnas). Solo agrega columnas: no toca datos.

ALTER TABLE tbl_venta
  ADD COLUMN venta_pago_id VARCHAR(30) NULL AFTER venta_online_entregado,
  ADD COLUMN venta_comision DECIMAL(10,2) NULL AFTER venta_pago_id,
  ADD COLUMN venta_comision_igv DECIMAL(10,2) NULL AFTER venta_comision,
  ADD UNIQUE KEY uq_venta_pago_id (venta_pago_id);
