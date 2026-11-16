-- Fase 2 del diseño de variantes: stock por variante (contador) movido por entradas y ventas.
--
--  * tbl_producto_serie.prod_var_id: color de cada moto (las series anteriores quedan en NULL hasta asignarles color
--    desde "Distribuir stock por variante" en el detalle del artículo).
--  * tbl_det_entrada_variante: desglose de cada línea de entrada por variante (cuántas unidades de cada color/talla).
--  * sp_mover_variante(tipo, variante, cantidad): suma (ENTRADA) o resta (SALIDA) stock a UNA variante. Valida que la
--    variante exista, que esté activa para entradas y que no quede en negativo. Se invoca junto a sp_actualizar_kardex,
--    que sigue llevando el total por producto. Regla de cuadre: suma de variantes = kardex_stock_actual.
--
-- DEPENDE de sql/producto_variantes.sql (usa tbl_producto_variante).
-- PRODUCCION: ejecutar justo antes de publicar el código nuevo. Dump previo sugerido: mysqldump ... tbl_producto_serie
--   tbl_det_entrada tbl_producto_variante > backups/variantes_stock_<timestamp>.sql
-- El SP no fija DEFINER (toma el usuario que lo crea), así no da el error 1449 al restaurarlo en local.
-- Probado en una base temporal con datos de ejemplo antes de aplicarlo en local.

-- 1) Color de cada moto
ALTER TABLE tbl_producto_serie
    ADD COLUMN prod_var_id INT NULL AFTER prod_ser_nro_motor,
    ADD KEY idx_serie_variante (prod_var_id),
    ADD CONSTRAINT fk_serie_variante FOREIGN KEY (prod_var_id) REFERENCES tbl_producto_variante (prod_var_id);

-- 2) Desglose de cada entrada por variante
CREATE TABLE IF NOT EXISTS tbl_det_entrada_variante (
    det_entrada_var_id INT NOT NULL AUTO_INCREMENT,
    det_entrada_id     INT NOT NULL,
    prod_var_id        INT NOT NULL,
    cantidad           INT NOT NULL,
    PRIMARY KEY (det_entrada_var_id),
    UNIQUE KEY uq_det_entrada_variante (det_entrada_id, prod_var_id),
    KEY idx_det_entrada_var_variante (prod_var_id),
    CONSTRAINT fk_det_entrada_var_det FOREIGN KEY (det_entrada_id) REFERENCES tbl_det_entrada (det_entrada_id),
    CONSTRAINT fk_det_entrada_var_var FOREIGN KEY (prod_var_id) REFERENCES tbl_producto_variante (prod_var_id),
    CONSTRAINT chk_det_entrada_var_cant CHECK (cantidad > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3) Procedimiento que mueve el stock de una variante
DROP PROCEDURE IF EXISTS sp_mover_variante;

DELIMITER $$

CREATE PROCEDURE sp_mover_variante(
    IN tipoMovimiento VARCHAR(10),
    IN varianteId INT,
    IN cantidad INT
)
BEGIN
    DECLARE stock_actual INT DEFAULT NULL;
    DECLARE estado_variante TINYINT DEFAULT NULL;

    IF tipoMovimiento NOT IN ('ENTRADA', 'SALIDA') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Tipo de movimiento debe ser ENTRADA o SALIDA';
    END IF;

    IF cantidad IS NULL OR cantidad <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cantidad de la variante debe ser mayor a cero';
    END IF;

    -- Se bloquea la fila para que dos movimientos simultáneos no pisen el stock
    SELECT prod_var_stock, prod_var_estado
      INTO stock_actual, estado_variante
      FROM tbl_producto_variante
     WHERE prod_var_id = varianteId
       FOR UPDATE;

    IF stock_actual IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La variante no existe';
    END IF;

    IF tipoMovimiento = 'ENTRADA' THEN
        IF estado_variante = 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La variante esta inactiva: no recibe entradas';
        END IF;
        UPDATE tbl_producto_variante SET prod_var_stock = stock_actual + cantidad WHERE prod_var_id = varianteId;
    ELSE
        IF stock_actual < cantidad THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Stock insuficiente en la variante';
        END IF;
        UPDATE tbl_producto_variante SET prod_var_stock = stock_actual - cantidad WHERE prod_var_id = varianteId;
    END IF;
END$$

DELIMITER ;

-- Verificación
SHOW COLUMNS FROM tbl_producto_serie LIKE 'prod_var_id';
SHOW CREATE TABLE tbl_det_entrada_variante;
SELECT routine_name FROM information_schema.routines WHERE routine_schema = DATABASE() AND routine_name = 'sp_mover_variante';
