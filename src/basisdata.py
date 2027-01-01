"""Koneksi database. Hanya modul ini yang tahu cara masuk sebagai admin atau pembaca."""
import psycopg

from . import konfigurasi as k

# Pertanyaan tentang satu database tidak boleh membaca database lain.
SKEMA_DATA = {"buoy": "ndbc_dw", "bps": "bps"}
TABEL_DATA = {
    "buoy": {"dim_station", "dim_date", "fact_observation"},
    "bps": {"dim_wilayah", "dim_indikator", "fakta_indikator"},
}


def kwargs_admin(db: str | None = None) -> dict:
    # TimeZone dikunci ke UTC: tanpa ini, `kolom::date` bergantung pada zona waktu komputer.
    return {"host": k.PG_HOST, "port": k.PG_PORT, "dbname": db or k.PG_DB, "user": k.PG_ADMIN_USER,
            "password": k.PG_ADMIN_PASSWORD, "connect_timeout": 5, "options": "-c TimeZone=UTC"}


def admin(db: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(**kwargs_admin(db), autocommit=autocommit)


def pembaca(basis_data: str, batas_ms: int = 5000) -> psycopg.Connection:
    return psycopg.connect(
        host=k.PG_HOST, port=k.PG_PORT, dbname=k.PG_DB, user=k.AKUN_PEMBACA,
        password=k.PG_PEMBACA_PASSWORD, connect_timeout=5,
        options=(f"-c TimeZone=UTC -c statement_timeout={batas_ms} -c default_transaction_read_only=on "
                 f"-c search_path={SKEMA_DATA[basis_data]}"),
    )
