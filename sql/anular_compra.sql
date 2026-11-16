-- Anular compra (Fase 1): solo cuando la compra es el último movimiento de cada producto que contiene.
--
--  * tbl_entrada: marca de anulación (la compra no se borra) con fecha, usuario y motivo.
--  * sp_revertir_entrada: deshace en tbl_kardex lo que hizo sp_actualizar_kardex('ENTRADA') de esa línea.
--    stock -= cantidad y costo_total_saldo -= cantidad * costo (restas exactas: la entrada sumó esos mismos valores),
--    precio vigente = total / stock (0 si alguno es 0), y restaura el último precio / cantidad de entrada con los de la
--    compra anterior (los pasa la vista; 0 si no hay). El trigger trg_kardex_hist_au registra el regreso del precio.
--
-- PRODUCCION: ejecutar justo antes de publicar el código nuevo. Dump previo sugerido:
--   mysqldump ... tbl_entrada tbl_kardex > backups/anular_compra_<timestamp>.sql
-- Aplicar (LOCAL):  mysql -h127.0.0.1 -uroot -p nexus_motos_local < sql/anular_compra.sql

ALTER TABLE tbl_entrada
    ADD COLUMN entrada_anulada TINYINT(1) NOT NULL DEFAULT 0,
    ADD COLUMN entrada_anulada_fecha DATETIME NULL,
    ADD COLUMN entrada_anulada_usuario_id INT NULL,
    ADD COLUMN entrada_anulada_motivo VARCHAR(200) NULL,
    ADD KEY fk_tbl_entrada_anulada_usuario_idx (entrada_anulada_usuario_id),
    ADD CONSTRAINT fk_tbl_entrada_anulada_usuario FOREIGN KEY (entrada_anulada_usuario_id) REFERENCES tbl_usuario (usuario_id);

DROP PROCEDURE IF EXISTS sp_revertir_entrada;

DELIMITER $$

CREATE DEFINER=CURRENT_USER PROCEDURE sp_revertir_entrada(
    IN productoId INT,
    IN cantidad INT,
    IN costo_unitario DECIMAL(7,2),
    IN ultimo_precio_anterior DECIMAL(7,2),
    IN ultima_cantidad_anterior INT
)
BEGIN
    DECLARE cant_actual INT DEFAULT NULL;
    DECLARE costo_total_actual DECIMAL(8,2) DEFAULT 0;
    DECLARE nuevo_cant INT DEFAULT 0;
    DECLARE nuevo_costo_total DECIMAL(8,2) DEFAULT 0;
    DECLARE nuevo_precio DECIMAL(7,2) DEFAULT 0;

    IF cantidad IS NULL OR cantidad <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cantidad a revertir debe ser mayor a cero';
    END IF;

    SELECT kardex_stock_actual, kardex_costo_total_saldo
      INTO cant_actual, costo_total_actual
      FROM tbl_kardex
     WHERE prod_id = productoId
       FOR UPDATE;

    IF cant_actual IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El producto no tiene kardex';
    END IF;

    SET nuevo_cant = cant_actual - cantidad;
    SET nuevo_costo_total = costo_total_actual - (cantidad * costo_unitario);

    IF nuevo_cant < 0 OR nuevo_costo_total < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No se puede revertir: el kardex quedaria negativo (hubo movimientos posteriores)';
    END IF;

    IF nuevo_cant <> 0 AND nuevo_costo_total <> 0 THEN
        SET nuevo_precio = nuevo_costo_total / nuevo_cant;
    END IF;

    UPDATE tbl_kardex
       SET kardex_fecha_mov = UTC_TIMESTAMP(),
           kardex_cantidad_total_entrada = ultima_cantidad_anterior,
           kardex_ultimo_precio_entrada = ultimo_precio_anterior,
           kardex_stock_actual = nuevo_cant,
           kardex_precio_vigente = nuevo_precio,
           kardex_costo_total_saldo = nuevo_costo_total
     WHERE prod_id = productoId;
END$$

DELIMITER ;

-- Verificación
SHOW COLUMNS FROM tbl_entrada LIKE 'entrada_anulada%';
SHOW PROCEDURE STATUS WHERE Db = DATABASE() AND Name = 'sp_revertir_entrada';
