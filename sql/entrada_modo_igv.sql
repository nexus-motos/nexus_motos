-- Modo en que se registró el precio de la compra: 1 = con IGV, 0 = sin IGV.
-- "Detalle compra" muestra la tabla de productos en ese mismo modo.
-- Las compras ya existentes quedan en 0 (sin IGV), que es como se mostraban hasta ahora: no se sabe en qué modo se digitaron.
-- Ejecutar ANTES de publicar el código que lo usa.
ALTER TABLE tbl_entrada
  ADD COLUMN entrada_precio_con_igv TINYINT(1) NOT NULL DEFAULT 0 AFTER entrada_igv;
