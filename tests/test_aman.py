import psycopg
import pytest

from src import basisdata
from src.pelaksana.aman import SqlDitolak, periksa
from src.pelaksana.jalankan import BATAS_BARIS, jalankan

DITERIMA = [
    "SELECT count(*) FROM dim_station", "SELECT 1;", "SELECT count(*) FROM ndbc_dw.dim_station -- komentar",
    "WITH a AS (SELECT * FROM dim_station) SELECT count(*) FROM a",
    "SELECT station_id FROM dim_station UNION ALL SELECT 'x'", "(SELECT 1) UNION (SELECT 2)",
    "SELECT * FROM generate_series(1, 3) g", "SELECT x.n FROM (SELECT count(*) n FROM fact_observation) x",
    "SELECT 'DELETE FROM dim_station; DROP TABLE x' AS teks", "SELECT station_name AS update FROM dim_station",
]
DITOLAK = [
    "", "DELETE FROM dim_station", "UPDATE dim_station SET payload = ''", "INSERT INTO dim_station DEFAULT VALUES",
    "DROP TABLE dim_station", "TRUNCATE dim_station", "CREATE TABLE x (a int)", "GRANT SELECT ON dim_station TO public",
    "SELECT 1; SELECT 2", "SELECT 1; DELETE FROM dim_station", "WITH x AS (DELETE FROM dim_station RETURNING *) SELECT * FROM x",
    "WITH x AS (INSERT INTO dim_station DEFAULT VALUES RETURNING *) SELECT * FROM x",
    "SELECT * INTO baru FROM dim_station", "SELECT * FROM dim_station FOR UPDATE", "COPY dim_station TO '/tmp/x'",
    "SET statement_timeout = 0", "SELECT set_config('statement_timeout', '0', false)", "EXPLAIN ANALYZE SELECT 1",
    "SELECT pg_sleep(10)", "SELECT pg_read_file('/etc/passwd')", "SELECT pg_catalog.pg_sleep(1)", "SELECT lo_create(0)",
    "SELECT query_to_xml('SELECT 1', true, true, '')", "DO $$ BEGIN END $$", "CALL x()",
    "SELECT * FROM evaluasi.dim_kunci", "SELECT * FROM dim_kunci", "SELECT * FROM pg_catalog.pg_roles", "SELECT * FROM pg_roles",
    "SELECT * FROM information_schema.tables", "SELECT * FROM bps.fakta_indikator", "SELECT * FROM fakta_indikator",
    "SELECT (SELECT count(*) FROM evaluasi.dim_soal)", "WITH dim_kunci AS (SELECT 1) SELECT * FROM evaluasi.dim_kunci",
    "bukan sql sama sekali",
]


@pytest.mark.parametrize("sql", DITERIMA)
def test_diterima(sql):
    periksa(sql, "buoy")


@pytest.mark.parametrize("sql", DITOLAK)
def test_ditolak(sql):
    with pytest.raises(SqlDitolak):
        periksa(sql, "buoy")


@pytest.mark.parametrize("sql", ["DELETE FROM ndbc_dw.dim_station", "UPDATE bps.fakta_indikator SET nilai = 0",
                                 "SELECT * FROM evaluasi.dim_kunci", "CREATE TABLE public.x (a int)", "CREATE TEMP TABLE x (a int)",
                                 "SELECT * FROM ndbc_dw.etl_batch"])
def test_izin_database_menolak_tanpa_pengurai(db, sql):
    """Lapis kedua: kalau pengurai tertipu, izin akun tetap menolak walaupun mode hanya-baca dimatikan."""
    with basisdata.pembaca("buoy") as c:
        c.execute("SET default_transaction_read_only = off")
        c.commit()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute(sql)


def test_dihentikan_setelah_lima_detik(db):
    h = jalankan("SELECT count(*) FROM fact_observation a, fact_observation b WHERE a.wave_height_meter < b.wave_height_meter", "buoy")
    assert h.status == "error" and "dihentikan" in h.pesan


def test_hasil_dipotong_dan_status_kosong(db):
    h = jalankan("SELECT * FROM fact_observation", "buoy")
    assert h.terpotong and len(h.baris) == BATAS_BARIS
    assert jalankan("SELECT avg(wave_height_meter) FROM fact_observation WHERE station_key = -1", "buoy").status == "kosong"
    assert jalankan("SELECT 1 WHERE false", "buoy").status == "kosong"
    assert jalankan("SELECT 0", "buoy").status == "ada_hasil"
    assert jalankan("SELECT tidak_ada FROM dim_station", "buoy").status == "error"
    assert jalankan("SELECT 1/0", "buoy").status == "error"


def test_zona_waktu_utc_dan_pagar_markdown(db):
    h = jalankan("```sql\nSELECT observed_at_utc::date, max(observed_at_utc) OVER () FROM fact_observation ORDER BY observed_at_utc DESC LIMIT 1;\n```", "buoy")
    assert h.baris == [["2026-07-23", "2026-07-23T10:20:00"]]
