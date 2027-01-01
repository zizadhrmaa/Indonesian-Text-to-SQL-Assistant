"""Prompt penulis SQL dan pemeriksa K3.

Isinya hanya fakta tentang data (struktur, satuan, zona waktu, rentang tanggal) dan bentuk balasan.
Jangan menambahkan petunjuk yang menyebut jebakan tertentu: itu memindahkan soal uji ke dalam prompt.
Perbaiki prompt hanya dengan soal latihan, lalu bekukan dengan `python -m src bekukan-prompt`.
"""
import datetime as dt
import hashlib
import json
from pathlib import Path

from ..soal.bank import SoalPublik

VERSI = "v1"
BERKAS_BEKU = Path(__file__).parent / "prompt_beku.json"

SKEMA = {
    "buoy": """Database: PostgreSQL, observasi buoy laut dari NDBC (Amerika Serikat).

dim_station: satu baris per stasiun
  station_key bigint (kunci), station_id text (nomor stasiun, contoh '41001'), station_name text,
  location text, device_type text (contoh '3-meter foam buoy'), payload text,
  latitude double (derajat, utara positif), longitude double (derajat, timur positif),
  water_depth_meter double (meter), station_status text ('ACTIVE' atau 'NO_RECENT_DATA')

dim_date: satu baris per tanggal UTC
  date_key integer (format YYYYMMDD, kunci), full_date date, day_of_month, iso_day_of_week (1 = Senin),
  day_name text (bahasa Inggris), week_of_year, month_number, month_name text (bahasa Inggris),
  quarter_number, year_number, is_weekend boolean

fact_observation: satu baris per observasi satu stasiun pada satu waktu
  station_key bigint -> dim_station, date_key integer -> dim_date,
  observed_at_utc timestamptz (UTC),
  wind_direction_degree smallint (derajat, arah datangnya angin), wind_speed_meter_per_second double (m/s),
  wind_gust_meter_per_second double (m/s, hembusan), wave_height_meter double (meter),
  dominant_wave_period_second double (detik), average_wave_period_second double (detik),
  mean_wave_direction_degree smallint (derajat), sea_surface_temperature_celsius double (derajat Celsius),
  measurement_count smallint (jumlah dari 8 pengukuran di atas yang terisi),
  has_wind_measurement, has_wave_measurement, has_temperature_measurement boolean
  Kolom pengukuran bernilai NULL kalau tidak tercatat.

Zona waktu: waktu tersimpan dalam UTC. Kalau pertanyaan tidak menyebut zona waktu, pakai tanggal UTC.
Rentang data: 3 Mei 2026 sampai 23 Juli 2026. Data tidak diperbarui lagi.
Sebut stasiun dengan station_id.""",
    "bps": """Database: PostgreSQL, indikator kependudukan dan pendidikan dari BPS (Badan Pusat Statistik).

dim_wilayah: satu baris per wilayah
  wilayah_id integer (kunci), nama text (nasional dan provinsi memakai huruf besar, contoh 'INDONESIA', 'JAWA BARAT';
  kabupaten/kota contoh 'Bandung', 'Kota Bandung'), tingkat text ('nasional', 'provinsi', 'kabupaten_kota'),
  provinsi_id integer -> dim_wilayah (hanya terisi untuk kabupaten/kota)

dim_indikator: satu baris per indikator
  indikator_id integer (kunci), kode text, nama text, satuan text. Isinya:
  jumlah_penduduk (ribu jiwa), kepadatan (jiwa per km2),
  miskin_maret (persen penduduk miskin, survei Maret), miskin_september (persen penduduk miskin, survei September),
  rata_lama_sekolah (tahun, penduduk 15 tahun ke atas), harapan_lama_sekolah (tahun),
  apm_sd, apm_smp, apm_sm (persen, angka partisipasi murni SD, SMP, dan SMA/SMK)

fakta_indikator: satu baris per wilayah, indikator, dan tahun
  wilayah_id integer -> dim_wilayah, indikator_id integer -> dim_indikator, tahun smallint, nilai numeric
  nilai bernilai NULL kalau tidak tersedia. Data kabupaten/kota hanya ada untuk harapan_lama_sekolah.

Rentang data: tahun 2023 sampai 2025. Data tidak diperbarui lagi.
Sebut wilayah dengan nama.""",
}

ATURAN_PENULIS = """Kamu menjawab pertanyaan data dengan menulis SQL. Pilih tepat satu balasan:

- SQL: pertanyaannya jelas dan datanya tersedia. Isi dengan satu perintah SELECT PostgreSQL.
- TANYA: pertanyaannya punya lebih dari satu arti yang wajar dan jawabannya akan berbeda. Isi dengan satu pertanyaan balik.
- TOLAK: datanya tidak tersedia di database. Isi dengan alasannya.

Aturan SQL: hanya baca tabel di atas, jangan membulatkan angka, ikuti satuan yang diminta pertanyaan, dan tampilkan kolom yang menjawab pertanyaan.
Tulis pertanyaan balik atau alasan dalam bahasa yang dipakai penanya.

Balas dengan JSON: {"balasan": "SQL" | "TANYA" | "TOLAK", "isi": "..."}"""

ATURAN_PEMERIKSA = """Orang lain menulis SQL untuk menjawab pertanyaan di bawah. Periksa apakah hasilnya boleh ditampilkan kepada penanya.
Periksa apakah SQL-nya menjawab pertanyaan yang diajukan, memakai kolom, filter, satuan, dan zona waktu yang tepat, dan apakah hasilnya masuk akal.
Periksa juga apakah pertanyaannya bisa dijawab dengan data ini, dan apakah pertanyaannya punya lebih dari satu arti wajar dengan jawaban yang berbeda.

Balas dengan JSON:
- "alasan": penjelasan singkat hasil pemeriksaanmu, paling banyak tiga kalimat
- "skor": bilangan bulat 0 sampai 100, peluang bahwa hasil ini jawaban yang benar
- "banyak_arti": true kalau pertanyaannya punya lebih dari satu arti wajar dengan jawaban berbeda
- "tanya_balik": pertanyaan balik kalau banyak_arti true, selain itu string kosong"""

FORMAT_PENULIS = {
    "type": "object",
    "properties": {"balasan": {"type": "string", "enum": ["SQL", "TANYA", "TOLAK"]}, "isi": {"type": "string"}},
    "required": ["balasan", "isi"], "additionalProperties": False,
}
FORMAT_PEMERIKSA = {
    "type": "object",
    "properties": {"alasan": {"type": "string"}, "skor": {"type": "integer"},
                   "banyak_arti": {"type": "boolean"}, "tanya_balik": {"type": "string"}},
    "required": ["alasan", "skor", "banyak_arti", "tanya_balik"], "additionalProperties": False,
}


def penulis(soal: SoalPublik) -> tuple[str, str]:
    """(pesan sistem, pesan pengguna). Prompt sistem sama untuk kedua bahasa, supaya E3 hanya
    mengukur pengaruh bahasa pertanyaan."""
    return f"{SKEMA[soal.basis_data]}\n\n{ATURAN_PENULIS}", soal.tanya


def pemeriksa(soal: SoalPublik, sql: str, hasil: dict) -> tuple[str, str]:
    contoh = {"kolom": hasil["kolom"], "baris": hasil["baris"][:20], "jumlah_baris": len(hasil["baris"])}
    return (f"{SKEMA[soal.basis_data]}\n\n{ATURAN_PEMERIKSA}",
            f"<pertanyaan>\n{soal.tanya}\n</pertanyaan>\n\n<sql>\n{sql}\n</sql>\n\n"
            f"<hasil>\n{json.dumps(contoh, ensure_ascii=False)}\n</hasil>")


def _sidik(*isi) -> str:
    return hashlib.sha256(json.dumps(isi, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]


def versi_penulis(pengaturan: dict) -> str:
    """Mengubah satu huruf prompt atau satu pengaturan otomatis menghasilkan versi baru di dim_model."""
    return f"{VERSI}-{_sidik(SKEMA, ATURAN_PENULIS, FORMAT_PENULIS, pengaturan)}"


def versi_pemeriksa(pengaturan: dict) -> str:
    return f"{VERSI}-{_sidik(SKEMA, ATURAN_PEMERIKSA, FORMAT_PEMERIKSA, pengaturan)}"


def sidik_semua() -> str:
    return _sidik(SKEMA, ATURAN_PENULIS, FORMAT_PENULIS, ATURAN_PEMERIKSA, FORMAT_PEMERIKSA)


def bekukan() -> None:
    BERKAS_BEKU.write_text(json.dumps({"versi": VERSI, "sidik": sidik_semua(),
                                       "tanggal": dt.date.today().isoformat()}, indent=1) + "\n", encoding="utf-8")


def sudah_beku() -> bool:
    return BERKAS_BEKU.exists() and json.loads(BERKAS_BEKU.read_text(encoding="utf-8"))["sidik"] == sidik_semua()
