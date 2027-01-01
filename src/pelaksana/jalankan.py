"""Menjalankan satu SELECT memakai akun pembaca. Hasilnya langsung berbentuk aman untuk JSON."""
import datetime as dt
import math
import re
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal

import psycopg

from .. import basisdata
from .aman import SqlDitolak, periksa

BATAS_MS = 5000
BATAS_BARIS = 1000
# Batas 5 detik hanya adil kalau query tidak saling berebut komputer.
_GILIRAN = threading.Semaphore(3)


@dataclass
class Hasil:
    status: str  # ada_hasil | kosong | error
    kolom: list = field(default_factory=list)
    baris: list = field(default_factory=list)
    terpotong: bool = False
    pesan: str | None = None
    milidetik: int = 0

    def json(self) -> dict | None:
        if self.status == "error":
            return None
        return {"kolom": self.kolom, "baris": self.baris, "terpotong": self.terpotong}


def _baku(v):
    """Nilai database -> nilai JSON. Bilangan bulat tetap int supaya bisa dibandingkan persis."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, Decimal):
        if not v.is_finite():
            return str(v)
        return int(v) if v == v.to_integral_value() and v.as_tuple().exponent >= 0 else float(v)
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    if isinstance(v, dt.datetime):
        if v.tzinfo:
            v = v.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return v.isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [_baku(x) for x in v]
    return str(v)


def bersihkan(sql: str) -> str:
    """Membuang pagar markdown dan titik koma penutup, tanpa mengubah isi query."""
    sql = sql.strip()
    if m := re.fullmatch(r"```(?:sql|postgresql)?\s*(.*?)\s*```", sql, flags=re.S | re.I):
        sql = m[1]
    return sql.rstrip("; \n\t\r")


def jalankan(sql: str, basis_data: str) -> Hasil:
    sql = bersihkan(sql)
    try:
        periksa(sql, basis_data)
    except SqlDitolak as e:
        return Hasil("error", pesan=f"ditolak: {e}")
    # Koneksi dibuka di luar try: database mati adalah gangguan kita, bukan kesalahan model.
    with _GILIRAN, basisdata.pembaca(basis_data, BATAS_MS) as c:
        c.execute("SET cursor_tuple_fraction = 1")  # rencana query sama dengan query biasa
        mulai = time.perf_counter()
        try:
            with c.cursor(name="hasil") as k:  # kursor di server: hasil raksasa tidak memenuhi memori
                k.execute(sql)
                baris = k.fetchmany(BATAS_BARIS + 1)
                kolom = [d.name for d in k.description]
        except psycopg.errors.QueryCanceled:
            return Hasil("error", pesan=f"dihentikan setelah {BATAS_MS} ms", milidetik=BATAS_MS)
        except (psycopg.OperationalError, psycopg.InterfaceError) as e:
            # SQLSTATE 53/54 = batas sumber daya karena query-nya; selain itu koneksi yang bermasalah.
            if not (getattr(e, "sqlstate", None) or "").startswith(("53", "54", "57014")):
                raise
            return Hasil("error", pesan=str(e).splitlines()[0])
        except psycopg.Error as e:
            return Hasil("error", pesan=str(e).splitlines()[0])
        ms = round((time.perf_counter() - mulai) * 1000)
        c.rollback()
    isi = [[_baku(v) for v in b] for b in baris[:BATAS_BARIS]]
    # Satu baris yang seluruhnya NULL (misalnya AVG tanpa data) sama kosongnya dengan nol baris.
    kosong = all(v is None for b in isi for v in b)
    return Hasil("kosong" if kosong else "ada_hasil", kolom, isi, len(baris) > BATAS_BARIS, None, ms)
