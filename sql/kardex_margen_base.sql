-- Margen base del kardex para el redondeo automatico del precio de venta.
--
-- kardex_porcentaje_utilidad guarda el margen YA ajustado para que el precio publico termine
-- en .00/.10/.20... (tienda/variables_utils.py::margen_precio_redondeado). Para no acumular
-- deriva al reaplicar el redondeo en cada compra, se recuerda el margen que eligio el usuario.
--
-- Ejecutar ANTES de publicar (el modelo TblKardex ya incluye la columna).

ALTER TABLE tbl_kardex
  ADD COLUMN kardex_margen_base DECIMAL(5,2) NULL AFTER kardex_porcentaje_utilidad;

-- Los productos existentes parten del margen que tienen hoy.
UPDATE tbl_kardex
SET kardex_margen_base = kardex_porcentaje_utilidad
WHERE kardex_margen_base IS NULL;
