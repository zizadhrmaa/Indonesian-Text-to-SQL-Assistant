"""Menyiapkan .env, klaster PostgreSQL lokal, data buoy, data BPS, dan akun pembaca.

Setiap langkah aman diulang: data yang sudah lengkap tidak dimuat lagi.
"""
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import psycopg
from psycopg import sql

from . import basisdata, konfigurasi as k

# Dipatok pada satu commit supaya kunci jawaban tidak berubah walaupun repo buoy diperbarui.
COMMIT_BUOY = "20eeb48c0cafc35141bdf6a3bdcc8ca41038392d"
URL_BUOY = ("https://raw.githubusercontent.com/zizadhrmaa/Ocean-Buoy-Data-Pipeline/"
            f"{COMMIT_BUOY}/Data%20Warehouse/export/database_export/")
BERKAS_BUOY = {
    "00_warehouse_pre.sql": "739e2f7e8ed2f2b01c42480aee30761a7c9ee4541985a9e875e83369aa570c5b",
    "10_dimensions_and_small_facts.sql": "d4e7fa9656cd4580ff53e4a5fedd9fdd871fac39571e4d4d7fdfc814e1ad937d",
    "20_fact_observation_001.sql": "3bb8cd74d902b80866e06cf3c928554ba59f6701a8e0f16ce45732d4217d5028",
    "20_fact_observation_002.sql": "cc6427f96b063c4077a39bac489edeb97be0f3d192e356b98e0de520a51a9ca3",
    "20_fact_observation_003.sql": "6d147ff014b4271048df0137b30dcdbf76e9f86819da83e1088b5f0f5249ecb9",
    "98_identity_sequences.sql": "14e43dd25a85d754f45055d9b78a7330c26fbdd2950f104430dd785c2e9f10b9",
    "99_warehouse_post.sql": "45e45af0e8c897e9baa5c312b982fa7561d66f2eca4d2e89af7978215e14d4c9",
}
HARAPAN_BUOY = {"dim_station": 90, "dim_date": 82, "fact_observation": 573475}
HARAPAN_BPS = 2595


def siapkan_env() -> None:
    tujuan = k.AKAR / ".env"
    if tujuan.exists():
        print(".env sudah ada, tidak diubah.")
        return
    isi = (k.AKAR / ".env.example").read_text(encoding="utf-8")
    for nama in ("PG_ADMIN_PASSWORD", "PG_PEMBACA_PASSWORD"):
        isi = isi.replace(f"{nama}=\n", f"{nama}={secrets.token_urlsafe(24)}\n")
    tujuan.write_text(isi, encoding="utf-8")
    print(f"Dibuat: {tujuan}. Kata sandi database diisi acak.")


# ---------------------------------------------------------------- klaster lokal

def _biner(nama: str) -> str:
    kandidat = [os.environ.get("PG_BIN", "")] + [
        str(p) for p in sorted(Path("C:/Program Files/PostgreSQL").glob("*/bin"),
                               key=lambda p: int(p.parent.name) if p.parent.name.isdigit() else 0, reverse=True)]
    for folder in kandidat:
        if folder and (p := shutil.which(nama, path=folder)):
            return p
    if p := shutil.which(nama):
        return p
    sys.exit(f"{nama} tidak ditemukan. Isi PG_BIN, atau pakai `docker compose up -d`.")


def klaster_mulai() -> None:
    """Klaster terpisah di .pgdata, supaya PostgreSQL lain di komputer ini tidak tersentuh."""
    if not k.PG_ADMIN_PASSWORD:
        sys.exit("PG_ADMIN_PASSWORD kosong. Jalankan `python -m src siapkan-env` dulu.")
    data = k.FOLDER_KLASTER
    if not (data / "PG_VERSION").exists():
        with tempfile.TemporaryDirectory() as t:
            sandi = Path(t) / "sandi"
            sandi.write_text(k.PG_ADMIN_PASSWORD, encoding="ascii")
            subprocess.run([_biner("initdb"), "-D", str(data), "-U", k.PG_ADMIN_USER, "-A", "scram-sha-256",
                            f"--pwfile={sandi}", "-E", "UTF8", "--locale=C"], check=True, stdout=subprocess.DEVNULL)
    if subprocess.run([_biner("pg_ctl"), "-D", str(data), "status"], stdout=subprocess.DEVNULL).returncode == 0:
        print("Klaster sudah berjalan.")
        return
    subprocess.run([_biner("pg_ctl"), "-D", str(data), "-l", str(k.AKAR / ".pgdata.log"), "-w",
                    "-o", f"-p {k.PG_PORT} -c listen_addresses=localhost -c shared_buffers=512MB -c work_mem=32MB", "start"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Klaster berjalan di port {k.PG_PORT}.")


def klaster_berhenti() -> None:
    subprocess.run([_biner("pg_ctl"), "-D", str(k.FOLDER_KLASTER), "-m", "fast", "stop"], check=True)


# ---------------------------------------------------------------- pemuatan

def pastikan_database() -> None:
    for sisa in range(10, -1, -1):
        try:
            with basisdata.admin("postgres", autocommit=True) as c:
                if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (k.PG_DB,)).fetchone():
                    c.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
                        sql.Identifier(k.PG_DB)))
            return
        except psycopg.OperationalError as e:
            if sisa == 0 or "authentication" in str(e):
                sys.exit(f"Database tidak bisa dihubungi di port {k.PG_PORT}: {e}")
            time.sleep(1)


def _jalankan_dump(c: psycopg.Connection, berkas: Path) -> None:
    """Menjalankan keluaran pg_dump tanpa psql: teks SQL biasa dan blok COPY ... FROM stdin."""
    perintah: list[bytes] = []

    def kirim() -> None:
        teks = b"".join(perintah)
        perintah.clear()
        if teks.strip():
            c.execute(teks)

    with berkas.open("rb") as f:
        for baris in f:
            if baris.startswith((b"\\restrict", b"\\unrestrict", b"SET client_encoding")):
                continue  # perintah khusus psql; encoding koneksi sudah UTF-8
            if baris.startswith(b"COPY ") and baris.rstrip().endswith(b"FROM stdin;"):
                kirim()
                with c.cursor().copy(baris) as salin:
                    for data in f:
                        if data.rstrip(b"\r\n") == b"\\.":
                            break
                        salin.write(data)
            else:
                perintah.append(baris)
    kirim()


def _unduh_buoy() -> None:
    k.FOLDER_UNDUHAN.mkdir(parents=True, exist_ok=True)
    for nama, sidik in BERKAS_BUOY.items():
        tujuan = k.FOLDER_UNDUHAN / nama
        if not tujuan.exists():
            print(f"Mengunduh {nama} ...")
            sementara = tujuan.with_suffix(".sebagian")
            with httpx.stream("GET", URL_BUOY + nama, timeout=120, follow_redirects=True) as r:
                r.raise_for_status()
                with sementara.open("wb") as f:
                    for potong in r.iter_bytes():
                        f.write(potong)
            sementara.replace(tujuan)
        with tujuan.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sidik:
                sys.exit(f"{tujuan} tidak cocok dengan sidik sha256-nya. Hapus berkas itu lalu ulangi.")


def _jumlah(c: psycopg.Connection, tabel: str) -> int | None:
    if c.execute("SELECT to_regclass(%s)", (tabel,)).fetchone()[0] is None:
        return None
    return c.execute(f"SELECT count(*) FROM {tabel}").fetchone()[0]


def muat_buoy() -> None:
    with basisdata.admin() as c:
        if all(_jumlah(c, f"ndbc_dw.{t}") == n for t, n in HARAPAN_BUOY.items()):
            print("Buoy: sudah lengkap.")
            return
        if c.execute("SELECT 1 FROM pg_namespace WHERE nspname='ndbc_dw'").fetchone():
            sys.exit("Schema ndbc_dw ada tetapi isinya tidak sesuai. Periksa dulu, lalu hapus sendiri sebelum memuat ulang.")
    _unduh_buoy()
    with basisdata.admin() as c:  # satu transaksi: kalau gagal di tengah, tidak ada yang tersisa
        for nama in BERKAS_BUOY:
            print(f"Memuat {nama} ...")
            _jalankan_dump(c, k.FOLDER_UNDUHAN / nama)
        for t, n in HARAPAN_BUOY.items():
            if (ada := _jumlah(c, f"ndbc_dw.{t}")) != n:
                raise RuntimeError(f"ndbc_dw.{t}: {ada} baris, seharusnya {n}")
    with basisdata.admin(autocommit=True) as c:
        c.execute("ANALYZE")
    print("Buoy: 573.475 observasi dimuat.")


def muat_bps() -> None:
    with basisdata.admin() as c:
        c.execute((k.AKAR / "sql/skema_bps.sql").read_text(encoding="utf-8"))
        c.commit()
        if _jumlah(c, "bps.fakta_indikator") == HARAPAN_BPS:
            print("BPS: sudah lengkap.")
            return
    if not Path(k.FOLDER_BPS or "-").is_dir():
        sys.exit("FOLDER_BPS di .env belum menunjuk ke folder 1_Data_Mentah_BPS.")
    hasil = subprocess.run([sys.executable, str(k.AKAR / "src/soal/muat_bps.py"), k.FOLDER_BPS],
                           capture_output=True, check=True, env=os.environ | {"PYTHONIOENCODING": "utf-8"})
    if hasil.stderr:
        print(hasil.stderr.decode("utf-8", "replace"), file=sys.stderr)
    with basisdata.admin() as c:
        c.execute(re.sub(rb"^(BEGIN; |COMMIT;)", b"", hasil.stdout, flags=re.M))
        if (ada := _jumlah(c, "bps.fakta_indikator")) != HARAPAN_BPS:
            raise RuntimeError(f"BPS: {ada} baris, seharusnya {HARAPAN_BPS}")
    print("BPS: 2.595 baris dimuat.")


def atur_pembaca() -> None:
    if not k.PG_PEMBACA_PASSWORD:
        sys.exit("PG_PEMBACA_PASSWORD kosong di .env.")
    with basisdata.admin() as c:
        c.execute((k.AKAR / "sql/izin_pembaca.sql").read_text(encoding="utf-8"))
        c.execute(sql.SQL("ALTER ROLE pembaca PASSWORD {}").format(sql.Literal(k.PG_PEMBACA_PASSWORD)))
    print("Akun pembaca: siap.")
