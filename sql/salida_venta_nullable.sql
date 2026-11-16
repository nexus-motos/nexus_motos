-- tbl_salida.venta_id debe aceptar NULL: las salidas internas (mermas, consumo, etc.) no vienen de una venta.
-- El modelo (TblSalida.venta, null=True) y la salida manual (agregar_salida) ya asumen NULL, pero la columna estaba NOT NULL
-- (también en el volcado de producción del 30-sep-2026), por eso registrar una salida manual fallaba con
-- "Column 'venta_id' cannot be null". La FK a tbl_venta se conserva: solo se permite que quede vacía.
--
-- PRODUCCION: ejecutar antes de publicar. Es seguro repetirlo: si la columna ya acepta NULL no cambia nada.
-- Dump previo sugerido: mysqldump ... tbl_salida > backups/tbl_salida_<timestamp>.sql
ALTER TABLE tbl_salida MODIFY COLUMN venta_id INT NULL;

-- Verificación
SHOW COLUMNS FROM tbl_salida LIKE 'venta_id';
