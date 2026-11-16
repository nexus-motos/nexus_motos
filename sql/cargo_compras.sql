-- Cargo nuevo "Compras" (tbl_cargo, id 5): personal que registra proveedores e ingresos y ve costos/reportes.
-- El id 4 es "Sin_cargo" (clientes). Los permisos de cada cargo viven en tienda/permisos.py (ids fijos: 1 Administrador,
-- 2 Almacenero, 3 Vendedor, 5 Compras).
--
-- Ejecutar ANTES de publicar el código nuevo (sin este cargo no hay a quién asignar los permisos de Compras).
-- Verificar antes que el id 5 esté libre:  SELECT * FROM tbl_cargo;
INSERT INTO tbl_cargo (cargo_id, cargo_emp_descrip)
SELECT 5, 'Compras'
WHERE NOT EXISTS (SELECT 1 FROM tbl_cargo WHERE cargo_id = 5 OR cargo_emp_descrip = 'Compras');

-- Verificación (deben verse 1 Administrador, 2 Almacenero, 3 Vendedor, 4 Sin_cargo y 5 Compras)
SELECT cargo_id, cargo_emp_descrip FROM tbl_cargo ORDER BY cargo_id;
