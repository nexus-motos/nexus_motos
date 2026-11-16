-- REINICIAR COMPRAS Y VENTAS (DESTRUCTIVO).
-- Vacía compras, ventas, salidas, series, financiamientos, comprobantes y el historial de precios,
-- pone el kardex y el stock de las variantes en cero y reinicia los correlativos.
-- Conserva: productos, variantes, imágenes, clientes, proveedores, usuarios, listas (tbl_opcion),
-- métodos de pago, tipos de documento, cargos y tbl_secuencia_codigo.
-- Kardex: conserva kardex_stock_minimo y kardex_margen_base; el margen vigente vuelve al margen base.
--
-- NO ejecutar en producción sin dump previo de las tablas afectadas (ver AGENTS.md, "Antes de borrar datos").
-- Uso: mysql -uroot -p<clave> -h127.0.0.1 nexus_motos_local < sql/reiniciar_compras_ventas.sql

START TRANSACTION;

-- 1) Kardex y variantes primero: el trigger del historial registra cada UPDATE, y el historial se vacía después.
UPDATE tbl_kardex
   SET kardex_cantidad_total_entrada = 0,
       kardex_cantidad_total_salida  = 0,
       kardex_ultimo_precio_entrada  = 0,
       kardex_ultimo_precio_salida   = 0,
       kardex_stock_actual           = 0,
       kardex_precio_vigente         = 0,
       kardex_costo_total_saldo      = 0,
       kardex_porcentaje_utilidad    = COALESCE(kardex_margen_base, kardex_porcentaje_utilidad);

UPDATE tbl_producto_variante SET prod_var_stock = 0;

-- 2) Hijos antes que padres.
DELETE FROM tbl_comprobante_pago;
DELETE FROM tbl_det_financiamiento;
DELETE FROM tbl_financiamiento;
DELETE FROM tbl_producto_serie;
DELETE FROM tbl_det_entrada_variante;
DELETE FROM tbl_det_entrada;
DELETE FROM tbl_entrada;
DELETE FROM tbl_det_salida;
DELETE FROM tbl_salida;
DELETE FROM tbl_det_venta;
DELETE FROM tbl_venta;
DELETE FROM tbl_kardex_historial;

COMMIT;

-- 3) Correlativos (los ALTER confirman implícitamente; van después del COMMIT).
ALTER TABLE tbl_comprobante_pago AUTO_INCREMENT = 1;
ALTER TABLE tbl_det_financiamiento AUTO_INCREMENT = 1;
ALTER TABLE tbl_financiamiento AUTO_INCREMENT = 1;
ALTER TABLE tbl_producto_serie AUTO_INCREMENT = 1;
ALTER TABLE tbl_det_entrada_variante AUTO_INCREMENT = 1;
ALTER TABLE tbl_det_entrada AUTO_INCREMENT = 1;
ALTER TABLE tbl_entrada AUTO_INCREMENT = 1;
ALTER TABLE tbl_det_salida AUTO_INCREMENT = 1;
ALTER TABLE tbl_salida AUTO_INCREMENT = 1;
ALTER TABLE tbl_det_venta AUTO_INCREMENT = 1;
ALTER TABLE tbl_venta AUTO_INCREMENT = 1;
ALTER TABLE tbl_kardex_historial AUTO_INCREMENT = 1;

-- 4) Verificación: todo debe dar 0.
SELECT (SELECT COUNT(*) FROM tbl_entrada) + (SELECT COUNT(*) FROM tbl_det_entrada) + (SELECT COUNT(*) FROM tbl_det_entrada_variante)
     + (SELECT COUNT(*) FROM tbl_venta) + (SELECT COUNT(*) FROM tbl_det_venta) + (SELECT COUNT(*) FROM tbl_salida)
     + (SELECT COUNT(*) FROM tbl_det_salida) + (SELECT COUNT(*) FROM tbl_producto_serie) + (SELECT COUNT(*) FROM tbl_financiamiento)
     + (SELECT COUNT(*) FROM tbl_det_financiamiento) + (SELECT COUNT(*) FROM tbl_comprobante_pago)
     + (SELECT COUNT(*) FROM tbl_kardex_historial) AS filas_restantes,
       (SELECT COALESCE(SUM(prod_var_stock), 0) FROM tbl_producto_variante) AS stock_variantes,
       (SELECT COALESCE(SUM(kardex_stock_actual), 0) FROM tbl_kardex) AS stock_kardex;
