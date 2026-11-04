-- Se ejecuta solo la primera vez que se crea el volumen de PostgreSQL.
-- "logistica_core" la crea la imagen a partir de POSTGRES_DB.
-- Cada módulo es dueño de su propia base de datos.
CREATE DATABASE logistica_registro;
CREATE DATABASE logistica_cobros;
CREATE DATABASE logistica_gestion_detalles;
CREATE DATABASE logistica_monitoreo;
CREATE DATABASE logistica_notificaciones;
