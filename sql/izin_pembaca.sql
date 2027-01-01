-- Akun yang menjalankan SQL buatan AI. Hanya SELECT pada enam tabel data.
-- Kata sandi diatur oleh src/siapkan.py dari .env, bukan di berkas ini.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pembaca') THEN
    CREATE ROLE pembaca LOGIN;
  END IF;
END $$;
ALTER ROLE pembaca NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 8;
ALTER ROLE pembaca SET default_transaction_read_only = on;
ALTER ROLE pembaca SET statement_timeout = '5s';
ALTER ROLE pembaca SET temp_file_limit = '1GB';

-- PUBLIC mendapat CREATE di schema public (PostgreSQL <= 14) dan TEMP di database secara bawaan.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
DO $$ BEGIN EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()); END $$;
DO $$ BEGIN EXECUTE format('GRANT CONNECT ON DATABASE %I TO pembaca', current_database()); END $$;

DO $$
DECLARE s TEXT;
BEGIN
  FOREACH s IN ARRAY ARRAY['ndbc_dw','bps','evaluasi','evaluasi_simulasi'] LOOP
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = s) THEN
      EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC, pembaca', s);
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM PUBLIC, pembaca', s);
      EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM PUBLIC, pembaca', s);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'ndbc_dw') THEN
    GRANT USAGE ON SCHEMA ndbc_dw TO pembaca;
    GRANT SELECT ON ndbc_dw.dim_station, ndbc_dw.dim_date, ndbc_dw.fact_observation TO pembaca;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'bps') THEN
    GRANT USAGE ON SCHEMA bps TO pembaca;
    GRANT SELECT ON bps.dim_wilayah, bps.dim_indikator, bps.fakta_indikator TO pembaca;
  END IF;
END $$;
