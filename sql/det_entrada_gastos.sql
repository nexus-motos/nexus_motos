-- Gastos adicionales por unidad en cada detalle de entrada.
-- Aplicar en local (nexus_motos_local) y en produccion (Railway).
ALTER TABLE tbl_det_entrada
  ADD COLUMN det_entrada_serv_log_not_con_igv DECIMAL(8,2) NOT NULL DEFAULT 0,
  ADD COLUMN det_entrada_serv_log_not_sin_igv DECIMAL(8,2) NOT NULL DEFAULT 0,
  ADD COLUMN det_entrada_tasa_dere_esta DECIMAL(8,2) NOT NULL DEFAULT 0,
  ADD COLUMN det_entrada_acond DECIMAL(8,2) NOT NULL DEFAULT 0;
