-- Anular venta: la venta no se borra, se marca (tbl_venta.venta_eliminado = 1, ya respetado por dashboard y reportes) y se
-- guardan quién, cuándo y por qué. Devuelve el stock al almacén al costo con que se vendió.
--
--  * tbl_venta: venta_anulada_fecha / venta_anulada_usuario_id / venta_anulada_motivo (auditoría).
--  * sp_revertir_salida: deshace en tbl_kardex una salida de venta: stock += cantidad y costo_total_saldo += cantidad * costo
--    (el costo congelado en tbl_det_venta.det_venta_precio_costo); precio vigente = total / stock. NO toca el último precio /
--    cantidad de entrada (son la referencia de las alertas de compra).
--
-- PRODUCCION: ejecutar justo antes de publicar el código nuevo. Dump previo sugerido:
--   mysqldump ... tbl_venta tbl_salida tbl_kardex tbl_producto_serie > backups/anular_venta_<timestamp>.sql
-- Aplicar (LOCAL):  mysql -h127.0.0.1 -uroot -p nexus_motos_local < sql/anular_venta.sql

ALTER TABLE tbl_venta
    ADD COLUMN venta_anulada_fecha DATETIME NULL,
    ADD COLUMN venta_anulada_usuario_id INT NULL,
    ADD COLUMN venta_anulada_motivo VARCHAR(200) NULL,
    ADD KEY fk_tbl_venta_anulada_usuario_idx (venta_anulada_usuario_id),
    ADD CONSTRAINT fk_tbl_venta_anulada_usuario FOREIGN KEY (venta_anulada_usuario_id) REFERENCES tbl_usuario (usuario_id);

DROP PROCEDURE IF EXISTS sp_revertir_salida;

DELIMITER $$

CREATE DEFINER=CURRENT_USER PROCEDURE sp_revertir_salida(
    IN productoId INT,
    IN cantidad INT,
    IN costo_unitario DECIMAL(7,2)
)
BEGIN
    DECLARE cant_actual INT DEFAULT NULL;
    DECLARE costo_total_actual DECIMAL(8,2) DEFAULT 0;
    DECLARE nuevo_cant INT DEFAULT 0;
    DECLARE nuevo_costo_total DECIMAL(8,2) DEFAULT 0;
    DECLARE nuevo_precio DECIMAL(7,2) DEFAULT 0;

    IF cantidad IS NULL OR cantidad <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cantidad a devolver debe ser mayor a cero';
    END IF;

    SELECT kardex_stock_actual, kardex_costo_total_saldo
      INTO cant_actual, costo_total_actual
      FROM tbl_kardex
     WHERE prod_id = productoId
       FOR UPDATE;

    IF cant_actual IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El producto no tiene kardex';
    END IF;

    SET nuevo_cant = cant_actual + cantidad;
    SET nuevo_costo_total = costo_total_actual + (cantidad * costo_unitario);

    IF nuevo_cant <> 0 AND nuevo_costo_total <> 0 THEN
        SET nuevo_precio = nuevo_costo_total / nuevo_cant;
    END IF;

    UPDATE tbl_kardex
       SET kardex_fecha_mov = UTC_TIMESTAMP(),
           kardex_stock_actual = nuevo_cant,
           kardex_precio_vigente = nuevo_precio,
           kardex_costo_total_saldo = nuevo_costo_total
     WHERE prod_id = productoId;
END$$

DELIMITER ;

-- Verificación
SHOW COLUMNS FROM tbl_venta LIKE 'venta_anulada%';
SHOW PROCEDURE STATUS WHERE Db = DATABASE() AND Name = 'sp_revertir_salida';
