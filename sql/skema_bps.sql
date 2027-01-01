-- Database kedua: indikator pendidikan dan kependudukan BPS, 2023-2025.
CREATE SCHEMA IF NOT EXISTS bps;
CREATE TABLE IF NOT EXISTS bps.dim_wilayah (
  wilayah_id   INT PRIMARY KEY,
  nama         TEXT NOT NULL,
  tingkat      TEXT NOT NULL CHECK (tingkat IN ('nasional','provinsi','kabupaten_kota')),
  provinsi_id  INT REFERENCES bps.dim_wilayah,
  CHECK ((tingkat = 'kabupaten_kota') = (provinsi_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS bps.dim_indikator (
  indikator_id INT PRIMARY KEY,
  kode         TEXT NOT NULL UNIQUE,
  nama         TEXT NOT NULL,
  satuan       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bps.fakta_indikator (
  wilayah_id   INT NOT NULL REFERENCES bps.dim_wilayah,
  indikator_id INT NOT NULL REFERENCES bps.dim_indikator,
  tahun        SMALLINT NOT NULL,
  nilai        NUMERIC,
  PRIMARY KEY (wilayah_id, indikator_id, tahun)
);
COMMENT ON TABLE bps.fakta_indikator IS 'Satu baris per wilayah, indikator, dan tahun. Baris nasional ikut tersimpan. nilai NULL = tidak tersedia di sumber.';
