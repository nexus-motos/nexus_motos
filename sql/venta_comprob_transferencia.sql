-- Comprobante de transferencia adjunto al registrar una venta con metodo "transferencia" o
-- "efectivo/transferencia". Mismo patron que tbl_det_financiamiento.det_finan_comprob_imagen
-- (solo el nombre de archivo; la imagen vive en staticfiles/tienda/img/comprobantes/).
-- Ejecutar ANTES de publicar: la vista nueva espera esta columna.

ALTER TABLE tbl_venta
  ADD COLUMN venta_comprob_transferencia VARCHAR(255) NULL AFTER venta_monto_transferencia;
