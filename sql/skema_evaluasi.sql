-- Warehouse hasil uji. Grain fakta_jawaban: satu soal, satu bahasa, satu model, satu versi prompt, satu percobaan.
-- Dikembangkan dari versi awal; alasan setiap tambahan ada di docs/keputusan.md.
-- src/gudang.py mengganti kata "evaluasi" menjadi "evaluasi_simulasi" untuk uji alur tanpa model.
CREATE SCHEMA IF NOT EXISTS evaluasi;
SET search_path = evaluasi;

CREATE TABLE IF NOT EXISTS dim_soal (
  soal_id    TEXT PRIMARY KEY,
  keluarga   TEXT NOT NULL,
  basis_data TEXT NOT NULL CHECK (basis_data IN ('buoy','bps')),
  jenis      TEXT NOT NULL CHECK (jenis IN
             ('biasa','waktu','kosong','agregasi','satuan','gabungan','ambigu','di_luar_data')),
  harapan    TEXT NOT NULL CHECK (harapan IN ('jawab','tanya','tolak')),
  tanya_id   TEXT NOT NULL,
  tanya_en   TEXT NOT NULL,
  bagian     TEXT NOT NULL CHECK (bagian IN ('latihan','uji')),
  lipatan    SMALLINT CHECK (lipatan BETWEEN 1 AND 5),
  urut       BOOLEAN NOT NULL DEFAULT false,
  CHECK ((bagian = 'uji') = (lipatan IS NOT NULL)),
  CHECK ((harapan = 'tanya') = (jenis = 'ambigu')),
  CHECK ((harapan = 'tolak') = (jenis = 'di_luar_data'))
);

CREATE TABLE IF NOT EXISTS dim_kunci (
  soal_id    TEXT NOT NULL REFERENCES dim_soal,
  tafsir     SMALLINT NOT NULL,
  arti       TEXT NOT NULL DEFAULT '',
  sql_kunci  TEXT NOT NULL,
  sql_pembanding TEXT NOT NULL,
  hasil      JSONB NOT NULL,          -- hasil query kunci, supaya penilaian ulang tidak menjalankannya lagi
  PRIMARY KEY (soal_id, tafsir)
);

-- Aturan 7: perubahan kunci setelah pengujian dimulai harus tercatat beserta alasannya.
CREATE TABLE IF NOT EXISTS riwayat_kunci (
  riwayat_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  soal_id    TEXT NOT NULL REFERENCES dim_soal,
  kunci_lama JSONB NOT NULL,
  kunci_baru JSONB NOT NULL,
  alasan     TEXT NOT NULL CHECK (length(btrim(alasan)) >= 10),
  waktu      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dim_model (
  model_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  nama       TEXT NOT NULL,           -- nama pendek: qwen, haiku, sonnet
  versi_prompt TEXT NOT NULL,         -- memuat sidik isi prompt dan pengaturan model
  versi_model TEXT NOT NULL,          -- ID model yang dikirim ke penyedia
  pengaturan JSONB NOT NULL DEFAULT '{}',
  UNIQUE (nama, versi_prompt)
);

CREATE TABLE IF NOT EXISTS fakta_jawaban (
  soal_id    TEXT NOT NULL REFERENCES dim_soal,
  bahasa     TEXT NOT NULL CHECK (bahasa IN ('id','en')),
  model_id   INT  NOT NULL REFERENCES dim_model,
  percobaan  SMALLINT NOT NULL CHECK (percobaan BETWEEN 0 AND 5),
  sql_model  TEXT,
  balasan    TEXT,                    -- pertanyaan balik atau alasan menolak
  status     TEXT NOT NULL CHECK (status IN ('ada_hasil','kosong','error','menolak','bertanya')),
  pesan_error TEXT,
  hasil      JSONB,
  benar      BOOLEAN,
  token_masuk INT, token_keluar INT, milidetik INT, milidetik_query INT,
  biaya_usd  NUMERIC(12,8) NOT NULL DEFAULT 0,
  waktu_uji  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (soal_id, bahasa, model_id, percobaan),
  CHECK ((status IN ('ada_hasil','kosong')) = (benar IS NOT NULL)),
  CHECK ((status IN ('ada_hasil','kosong')) = (hasil IS NOT NULL)),
  CHECK (status <> 'error' OR pesan_error IS NOT NULL)
);

-- Batch yang sudah dikirim (dan akan ditagih) tetapi hasilnya belum diambil. Mencegah bayar dua kali.
CREATE TABLE IF NOT EXISTS antrian_batch (
  batch_id   TEXT PRIMARY KEY,
  model_id   INT NOT NULL REFERENCES dim_model,
  isi        JSONB NOT NULL,          -- daftar custom_id
  selesai    BOOLEAN NOT NULL DEFAULT false,
  dikirim    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Jawaban model pemeriksa untuk K3. Terpisah dari keputusan, karena keputusan bergantung pada ambang.
CREATE TABLE IF NOT EXISTS fakta_pemeriksaan (
  soal_id    TEXT NOT NULL,
  bahasa     TEXT NOT NULL,
  model_id   INT  NOT NULL,
  percobaan  SMALLINT NOT NULL DEFAULT 0 CHECK (percobaan = 0),
  pemeriksa  TEXT NOT NULL,
  versi_prompt TEXT NOT NULL,
  skor       REAL NOT NULL CHECK (skor BETWEEN 0 AND 1),
  banyak_arti BOOLEAN NOT NULL,
  tanya_balik TEXT,
  alasan     TEXT,
  token_masuk INT, token_keluar INT, milidetik INT,
  biaya_usd  NUMERIC(12,8) NOT NULL DEFAULT 0,
  waktu_uji  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (soal_id, bahasa, model_id, pemeriksa, versi_prompt),
  FOREIGN KEY (soal_id, bahasa, model_id, percobaan) REFERENCES fakta_jawaban
);

-- Ambang dipilih ulang untuk setiap c, jadi hukuman ikut menjadi bagian kunci.
CREATE TABLE IF NOT EXISTS fakta_keputusan (
  soal_id    TEXT NOT NULL,
  bahasa     TEXT NOT NULL,
  model_id   INT  NOT NULL,
  percobaan  SMALLINT NOT NULL DEFAULT 0 CHECK (percobaan = 0),
  penilai    TEXT NOT NULL CHECK (penilai IN ('K0','K1','K2','K3','TOLAK')),
  skenario   TEXT NOT NULL CHECK (skenario IN ('silang5','buoy_ke_bps')),
  hukuman    NUMERIC NOT NULL CHECK (hukuman >= 0),
  keyakinan  REAL NOT NULL CHECK (keyakinan BETWEEN 0 AND 1),
  ambang     REAL,                    -- di atas 1 berarti "jangan pernah tampilkan"
  keputusan  TEXT NOT NULL CHECK (keputusan IN ('jawab','tanya','tolak')),
  PRIMARY KEY (soal_id, bahasa, model_id, penilai, skenario, hukuman),
  FOREIGN KEY (soal_id, bahasa, model_id, percobaan) REFERENCES fakta_jawaban,
  CHECK ((penilai IN ('K2','K3')) = (ambang IS NOT NULL))
);

-- Jawaban mentah model, sebelum penilai bekerja. "tepat" = sikap dan jawabannya sesuai harapan.
CREATE OR REPLACE VIEW v_jawaban AS
SELECT j.*, m.nama AS model, m.versi_prompt, s.keluarga, s.basis_data, s.jenis, s.harapan, s.bagian,
  CASE s.harapan WHEN 'jawab' THEN coalesce(j.benar, false)
                 WHEN 'tanya' THEN j.status = 'bertanya'
                 ELSE j.status = 'menolak' END AS tepat
FROM fakta_jawaban j JOIN dim_soal s USING (soal_id) JOIN dim_model m USING (model_id);

-- Kategori setiap keputusan. Lima kategori ini saling lepas dan jumlahnya selalu sama dengan jumlah soal.
CREATE OR REPLACE VIEW v_keputusan AS
SELECT k.*, m.nama AS model, m.versi_prompt, s.keluarga, s.basis_data, s.jenis, s.harapan, s.lipatan, j.benar,
  CASE WHEN k.keputusan = 'jawab' AND s.harapan = 'jawab' AND j.benar THEN 'tepat'
       WHEN k.keputusan = 'jawab' AND s.harapan = 'tanya' AND j.benar THEN 'tafsir_sah'
       WHEN k.keputusan = 'jawab' THEN 'salah_tampil'
       WHEN k.keputusan = s.harapan THEN 'tepat'
       WHEN s.harapan = 'jawab' THEN 'terlalu_hati_hati'
       ELSE 'salah_pilih' END AS kategori
FROM fakta_keputusan k
JOIN dim_soal s USING (soal_id)
JOIN dim_model m USING (model_id)
JOIN fakta_jawaban j USING (soal_id, bahasa, model_id, percobaan);

-- Nilai per soal: +1 tepat, 0 terlalu hati-hati / salah pilih / tafsir sah, -c salah tampil.
CREATE OR REPLACE FUNCTION nilai_soal(c NUMERIC, s TEXT DEFAULT 'silang5')
RETURNS TABLE (soal_id TEXT, bahasa TEXT, model_id INT, penilai TEXT, nilai NUMERIC) LANGUAGE sql STABLE AS $$
  SELECT v.soal_id, v.bahasa, v.model_id, v.penilai,
    CASE v.kategori WHEN 'tepat' THEN 1 WHEN 'salah_tampil' THEN -c ELSE 0 END
  FROM evaluasi.v_keputusan v
  WHERE v.hukuman = c AND v.skenario = s
$$;
