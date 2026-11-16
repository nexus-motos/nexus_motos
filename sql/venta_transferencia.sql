-- Metodo de pago "mixto" pasa a significar efectivo + transferencia (ya no efectivo + credito en cuotas).
-- Se quita "credito" del selector de ventas nuevas en el codigo (no se borra la fila: historial intacto).
-- Ejecutar ANTES de publicar: la vista nueva espera la columna venta_monto_transferencia y los textos
-- 'efectivo/transferencia' / 'transferencia' en tbl_metodo_pago.

ALTER TABLE tbl_venta
  ADD COLUMN venta_monto_transferencia DECIMAL(8,2) NULL AFTER venta_monto_efectivo;

UPDATE tbl_metodo_pago SET metodo_pago_descrip = 'efectivo/transferencia' WHERE metodo_pago_descrip = 'mixto';
INSERT INTO tbl_metodo_pago (metodo_pago_descrip) VALUES ('transferencia');
