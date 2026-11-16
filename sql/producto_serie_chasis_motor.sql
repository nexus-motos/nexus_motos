-- tbl_producto_serie: prod_ser_serie -> prod_ser_nro_chasis (UNICO) + nuevo prod_ser_nro_motor.
--
--  * Motos: nro_chasis = VIN de 17 caracteres (sin I, O, Q); nro_motor hasta 20 alfanumericos.
--  * Accesorios: un solo codigo de serie (largo variable, hasta 40) en nro_chasis; nro_motor queda NULL.
--  * La columna se mantiene en VARCHAR(40): hay series previas de 25 caracteres y los accesorios
--    pueden tener mas de 17. El largo de 17 del VIN se exige en la aplicacion (solo motos).
--  * nro_motor admite NULL: las series anteriores no tienen motor.
--
-- Orden de despliegue: ejecutar este script ANTES de publicar el codigo nuevo
-- (el codigo viejo usa prod_ser_serie y el nuevo prod_ser_nro_chasis).
--
-- 1) PRE-CHEQUEO (debe devolver 0 filas): el indice unico falla si hay series repetidas.
--    La coleccion utf8mb4_0900_ai_ci ignora mayusculas/tildes, asi que 'abc' y 'ABC' cuentan como repetidas.
SELECT prod_ser_serie, COUNT(*) AS veces
FROM tbl_producto_serie
GROUP BY prod_ser_serie
HAVING COUNT(*) > 1;

-- 2) CAMBIO (hacer dump de tbl_producto_serie a backups/ antes, con timestamp en el nombre)
ALTER TABLE tbl_producto_serie
    CHANGE COLUMN prod_ser_serie prod_ser_nro_chasis VARCHAR(40) NOT NULL,
    ADD COLUMN prod_ser_nro_motor VARCHAR(20) NULL AFTER prod_ser_nro_chasis,
    ADD UNIQUE KEY uq_producto_serie_nro_chasis (prod_ser_nro_chasis);

-- 3) VERIFICACION
SHOW CREATE TABLE tbl_producto_serie;
SELECT COUNT(*) AS filas FROM tbl_producto_serie;
