-- Listas configurables: una sola tabla (tbl_opcion) para Tipos, Marcas (cada marca pertenece a un tipo),
-- Colores, Tallas y Categorías. Se administran en Configuración → Variables (una pestaña por lista).
--
--  * Los productos siguen guardando TEXTO (prod_tipo, prod_marca, prod_categoria, prod_var_color, prod_var_talla):
--    por eso las opciones NO se renombran ni se borran, solo se desactivan.
--  * El tipo MOTOCICLETA es de sistema: agrupa las marcas de motos y no se desactiva.
--  * Reemplaza a tbl_color: sus colores se copian aquí (con su estado) y la tabla se elimina.
--
-- Ejecutar en producción DESPUÉS de producto_variantes.sql (que crea tbl_color) y ANTES de publicar el código
-- nuevo (el código nuevo lee tbl_opcion; el anterior falla sin tbl_color).
-- Dump previo sugerido: mysqldump ... tbl_color tbl_producto > backups/listas_<timestamp>.sql

CREATE TABLE IF NOT EXISTS tbl_opcion (
    opcion_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    opcion_lista VARCHAR(20) NOT NULL,              -- TIPO, MARCA, COLOR, TALLA, CATEGORIA
    opcion_nombre VARCHAR(45) NOT NULL,             -- en mayúsculas
    opcion_padre_id INT NULL,                       -- solo MARCA: el TIPO al que pertenece
    opcion_orden INT NOT NULL DEFAULT 0,            -- orden de presentación (tallas: XS..XXL)
    opcion_estado TINYINT(1) NOT NULL DEFAULT 1,
    -- Columna auxiliar para el único: con NULL en el padre MySQL no detecta duplicados
    opcion_padre_clave INT AS (IFNULL(opcion_padre_id, 0)) STORED,
    UNIQUE KEY uq_opcion (opcion_lista, opcion_padre_clave, opcion_nombre),
    KEY idx_opcion_lista (opcion_lista, opcion_estado),
    CONSTRAINT fk_opcion_padre FOREIGN KEY (opcion_padre_id) REFERENCES tbl_opcion (opcion_id)
) DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;   -- la misma de tbl_producto (se comparan sus textos)

-- Tipos (en singular, como ya se guardan en tbl_producto.prod_tipo)
INSERT IGNORE INTO tbl_opcion (opcion_lista, opcion_nombre, opcion_orden) VALUES
    ('TIPO', 'MOTOCICLETA', 0),
    ('TIPO', 'CASCO', 1),
    ('TIPO', 'GUANTE', 2),
    ('TIPO', 'CAJUELA', 3),
    ('TIPO', 'CASACA', 4);

-- Marcas de cada tipo
INSERT IGNORE INTO tbl_opcion (opcion_lista, opcion_nombre, opcion_padre_id, opcion_orden)
SELECT 'MARCA', m.nombre, t.opcion_id, m.orden
FROM (
    SELECT 'MOTOCICLETA' AS tipo, 'NEXUS' AS nombre, 1 AS orden UNION ALL
    SELECT 'MOTOCICLETA', 'WANXIN', 2 UNION ALL
    SELECT 'MOTOCICLETA', 'ZONGSHEN', 3 UNION ALL
    SELECT 'MOTOCICLETA', 'SSENDA', 4 UNION ALL
    SELECT 'MOTOCICLETA', 'RONCO', 5 UNION ALL
    SELECT 'CASCO', 'AGV', 1 UNION ALL
    SELECT 'CASCO', 'SHAFT', 2 UNION ALL
    SELECT 'CASCO', 'HJC', 3 UNION ALL
    SELECT 'CASCO', 'SMK', 4 UNION ALL
    SELECT 'CASCO', 'LS2', 5 UNION ALL
    SELECT 'CASCO', 'MT HELMETS', 6 UNION ALL
    SELECT 'GUANTE', 'ALPINESTARS', 1 UNION ALL
    SELECT 'GUANTE', 'FOX', 2 UNION ALL
    SELECT 'CAJUELA', 'SHAD', 1 UNION ALL
    SELECT 'CAJUELA', 'TST', 2 UNION ALL
    SELECT 'CASACA', 'REVIT', 1 UNION ALL
    SELECT 'CASACA', 'SCOYCO', 2
) m
JOIN tbl_opcion t ON t.opcion_lista = 'TIPO' AND t.opcion_nombre = m.tipo;

-- Tallas, en su orden
INSERT IGNORE INTO tbl_opcion (opcion_lista, opcion_nombre, opcion_orden) VALUES
    ('TALLA', 'XS', 1), ('TALLA', 'S', 2), ('TALLA', 'M', 3), ('TALLA', 'L', 4), ('TALLA', 'XL', 5), ('TALLA', 'XXL', 6);

-- Categorías de motos
INSERT IGNORE INTO tbl_opcion (opcion_lista, opcion_nombre, opcion_orden) VALUES
    ('CATEGORIA', 'AVENTURA', 1), ('CATEGORIA', 'CARGA', 2), ('CATEGORIA', 'DEPORTIVA', 3), ('CATEGORIA', 'ELÉCTRICA', 4),
    ('CATEGORIA', 'SCOOTER', 5), ('CATEGORIA', 'SEMIDEPORTIVA', 6), ('CATEGORIA', 'URBANA', 7), ('CATEGORIA', 'PISTERA', 8),
    ('CATEGORIA', 'PASEO', 9), ('CATEGORIA', 'TODOTERRENO', 10), ('CATEGORIA', 'TRIMOVIL', 11), ('CATEGORIA', 'CHOPPER', 12);

-- Colores: se copian de tbl_color (con su estado) y se elimina esa tabla
INSERT IGNORE INTO tbl_opcion (opcion_lista, opcion_nombre, opcion_orden, opcion_estado)
SELECT 'COLOR', color_nombre, color_id, color_estado FROM tbl_color;

DROP TABLE tbl_color;

-- Las categorías nuevas pueden tener nombres más largos: hasta 3 de 25 caracteres separadas por ", "
ALTER TABLE tbl_producto
    MODIFY COLUMN prod_categoria VARCHAR(100) NULL;

-- Verificación
SELECT opcion_lista, COUNT(*) AS opciones, SUM(opcion_estado) AS activas FROM tbl_opcion GROUP BY opcion_lista;

-- Revisión: productos cuyo tipo o marca no está en las listas (datos anteriores). Se conservan y se muestran al editar,
-- pero no salen en los filtros del catálogo hasta agregarlos en Configuración → Variables.
SELECT p.prod_id, p.prod_codigo_interno, p.prod_tipo, p.prod_marca
FROM tbl_producto p
WHERE NOT EXISTS (
    SELECT 1 FROM tbl_opcion m
    JOIN tbl_opcion t ON t.opcion_id = m.opcion_padre_id
    WHERE m.opcion_lista = 'MARCA' AND t.opcion_nombre = p.prod_tipo AND m.opcion_nombre = p.prod_marca
);
