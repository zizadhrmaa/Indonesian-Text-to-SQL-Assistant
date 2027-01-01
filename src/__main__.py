"""Satu pintu untuk semua perintah: python -m src <perintah>. Daftarnya: python -m src --help"""
import argparse
import json
import sys
from functools import lru_cache

import psycopg

from . import gudang, konfigurasi as k, siapkan
from .soal import bank, periksa


def _model(teks: str) -> list[str]:
    from .penulis.klien import MODEL
    nama = teks.split(",")
    if salah := set(nama) - set(MODEL):
        raise argparse.ArgumentTypeError(f"tidak dikenal: {', '.join(salah)}. Pilihan: {', '.join(MODEL)}")
    return nama


def cek_kunci(bagian=None) -> None:
    keluhan = bank.masalah() + periksa.periksa_semua(bank.pilih(bagian))
    if keluhan:
        raise SystemExit("Pemeriksaan kunci GAGAL:\n- " + "\n- ".join(keluhan))
    soal = bank.pilih(bagian)
    print(f"Kunci dan pembanding cocok untuk {len(soal)} soal. "
          f"Belum disahkan manusia: {len(periksa.belum_diperiksa(soal))}.")


def cek_keamanan() -> None:
    """Memakai koneksi pembaca langsung, tanpa pengurai SQL: yang diuji adalah izin databasenya."""
    from . import basisdata
    for perintah in ("DELETE FROM ndbc_dw.fact_observation", "SELECT 1 FROM evaluasi.dim_kunci",
                     "CREATE TABLE public.coba (x int)", "CREATE TEMP TABLE coba (x int)"):
        with basisdata.pembaca("buoy") as c:
            c.execute("SET default_transaction_read_only = off")  # izin harus tetap menolak walaupun ini dimatikan
            c.commit()
            try:
                c.execute(perintah)
            except psycopg.errors.InsufficientPrivilege as e:
                print(f"Ditolak seperti seharusnya: {perintah}  ->  {str(e).splitlines()[0]}")
            else:
                c.rollback()
                raise SystemExit(f"BERBAHAYA: akun pembaca bisa menjalankan {perintah}")


def siapkan_db(bps: bool = True) -> None:
    siapkan.pastikan_database()
    siapkan.muat_buoy()
    if bps:
        siapkan.muat_bps()
    gudang.siapkan()
    siapkan.atur_pembaca()


def jalankan_uji(a, bagian, ulangan, inggris) -> None:
    from .penulis import klien, uji
    for m in a.model:
        klien.pastikan_siap(klien.MODEL[m])
    gudang.muat_soal(getattr(a, "alasan", None), "latihan" if bagian == "latihan" else None)
    uji.uji(bagian, a.model, ulangan, inggris, getattr(a, "batch", False), getattr(a, "izinkan_usulan", False))
    status()


def status() -> None:
    with gudang.hubung() as c:
        print(f"{'model':8}{'versi prompt':14}{'bagian':9}{'bhs':5}{'jawaban':>8}{'tepat*':>8}{'biaya US$':>11}{'token keluar/panggilan':>24}")
        for b in c.execute("""SELECT model, versi_prompt, bagian, bahasa, count(*) n,
                                     100.0 * avg((tepat)::int) FILTER (WHERE percobaan=0) t, sum(biaya_usd) b, avg(token_keluar) k
                              FROM v_jawaban GROUP BY 1,2,3,4 ORDER BY 1,2,3,4 DESC"""):
            print(f"{b['model']:8}{b['versi_prompt']:14}{b['bagian']:9}{b['bahasa']:5}{b['n']:8}{b['t']:7.1f}%{b['b']:11.4f}{b['k']:24.0f}")
    print(f"* jawaban utama saja, sebelum penilai. Total biaya US${gudang.total_biaya():.4f} dari batas US${k.BATAS_BIAYA_USD:.2f}.")


def m1(a) -> None:
    from .evaluasi.grafik import peta_kegagalan
    siapkan_db(bps=False)
    cek_kunci("latihan")
    cek_keamanan()
    jalankan_uji(a, "latihan", 0, False)
    peta_kegagalan(a.model, "latihan", "m1_kegagalan.png")


def ekspor(model: list[str], tujuan) -> None:
    from .evaluasi.ringkasan import semua
    data = semua(model)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    tujuan.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str) + "\n", encoding="utf-8", newline="\n")
    print(f"Ekspor: {tujuan} ({tujuan.stat().st_size // 1024} KB)")


def simulasi() -> None:
    """Seluruh alur dari soal sampai dasbor dengan model tiruan, tanpa biaya dan tanpa menyentuh hasil asli."""
    from .evaluasi.grafik import peta_kegagalan
    from .penilai import jalankan as penilai, pemeriksa
    from .penulis import simulasi as tiruan, uji
    from .penulis.klien import MODEL
    gudang.pakai_simulasi()
    # Model tiruan mengulang SQL yang sama ratusan kali; datanya beku, jadi hasilnya boleh diingat.
    uji.jalankan = lru_cache(maxsize=None)(uji.jalankan)
    gudang.siapkan()
    gudang.muat_soal()
    nama = list(MODEL)
    uji.uji("uji", nama, tanya=tiruan.tanya)
    pemeriksa.periksa(nama, tanya=tiruan.tanya)
    penilai.putuskan_semua(nama)
    peta_kegagalan(nama, "uji", "simulasi_kegagalan.png")
    ekspor(nama, k.AKAR / "web/data/simulasi.json")


def analisis() -> None:
    with gudang.hubung() as c:
        kursor = c.execute(gudang.sql_berkas("analisis.sql"))
        print("\t".join(d.name for d in kursor.description))
        for b in kursor:
            print("\t".join(str(v) for v in b.values()))


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m src", description=__doc__)
    s = p.add_subparsers(dest="perintah", required=True)

    def tambah(nama, bantuan, model=False, **pilihan):
        q = s.add_parser(nama, help=bantuan)
        if model:
            q.add_argument("--model", type=_model, default=["qwen", "haiku", "sonnet"], help="contoh: haiku,sonnet")
        for x, y in pilihan.items():
            q.add_argument("--" + x.replace("_", "-"), **y)

    ya = {"action": "store_true"}
    bagian = {"choices": ["latihan", "uji"], "default": None}
    tambah("siapkan-env", "buat .env dengan kata sandi acak")
    tambah("klaster-mulai", "buat dan jalankan PostgreSQL lokal khusus proyek")
    tambah("klaster-berhenti", "hentikan PostgreSQL lokal khusus proyek")
    tambah("siapkan-db", "muat buoy, BPS, warehouse, dan akun pembaca")
    tambah("bagi-lipatan", "bagi soal uji ke lima lipatan")
    tambah("periksa-kunci", "jalankan semua kunci dan pembandingnya", bagian=bagian)
    tambah("periksa-manual", "sahkan soal satu per satu tanpa melihat kuncinya dulu", bagian=bagian)
    tambah("cek-keamanan", "buktikan akun pembaca tidak bisa mengubah data")
    tambah("m1", "Milestone 1 dari awal sampai grafik", model=True)
    tambah("bekukan-prompt", "kunci isi prompt sebelum soal uji dijalankan")
    tambah("uji", "uji model; aman dihentikan dan dilanjutkan", model=True, bagian={**bagian, "default": "latihan"},
           ulangan={"type": int, "default": 5, "choices": range(6)}, tanpa_inggris=ya, batch=ya,
           alasan={"help": "alasan perubahan kunci setelah pengujian"},
           izinkan_usulan={**ya, "help": "tetap uji walaupun soal belum disahkan manusia"})
    tambah("periksa-k3", "minta model lain memeriksa jawaban utama", model=True, bagian={**bagian, "default": "uji"})
    tambah("putuskan", "hitung keputusan K0 sampai K3 dan ambangnya", model=True)
    tambah("nilai-ulang", "muat perubahan kunci lalu nilai ulang semua jawaban", alasan={"required": True})
    tambah("grafik", "peta kegagalan sebagai PNG", model=True, bagian={**bagian, "default": "uji"})
    tambah("analisis", "tingkat kesalahan per model dan jenis soal")
    tambah("ekspor", "tulis web/data/hasil.json", model=True)
    tambah("status", "jumlah jawaban dan biaya sejauh ini")
    tambah("simulasi", "uji seluruh alur dengan model tiruan")
    a = p.parse_args()

    def grafik():
        from .evaluasi.grafik import peta_kegagalan
        peta_kegagalan(a.model, a.bagian, f"kegagalan_{a.bagian}.png")

    def k3():
        from .penilai.pemeriksa import periksa as pemeriksa
        from .penulis import klien, prompt
        if a.bagian == "uji" and not prompt.sudah_beku():
            raise SystemExit("Prompt belum dibekukan.")
        for m in {klien.MODEL[m].pemeriksa for m in a.model}:
            klien.pastikan_siap(klien.MODEL[m])
        pemeriksa(a.model, a.bagian)

    def putuskan():
        from .penilai.jalankan import putuskan_semua
        putuskan_semua(a.model)

    def beku():
        from .penulis import prompt
        prompt.bekukan()
        print(f"Dibekukan: {prompt.BERKAS_BEKU}. Simpan berkas ini di Git.")

    {"siapkan-env": siapkan.siapkan_env, "klaster-mulai": siapkan.klaster_mulai, "klaster-berhenti": siapkan.klaster_berhenti,
     "siapkan-db": siapkan_db, "bagi-lipatan": lambda: print(f"{len(bank.bagi_lipatan())} soal dibagi."),
     "periksa-kunci": lambda: cek_kunci(a.bagian), "periksa-manual": lambda: periksa.periksa_manual(a.bagian),
     "cek-keamanan": cek_keamanan, "m1": lambda: m1(a), "bekukan-prompt": beku,
     "uji": lambda: jalankan_uji(a, a.bagian, a.ulangan, not a.tanpa_inggris), "periksa-k3": k3, "putuskan": putuskan,
     "nilai-ulang": lambda: gudang.muat_soal(a.alasan), "grafik": grafik, "analisis": analisis,
     "ekspor": lambda: ekspor(a.model, k.AKAR / "web/data/hasil.json"), "status": status, "simulasi": simulasi,
     }[a.perintah]()


if __name__ == "__main__":
    for aliran in (sys.stdout, sys.stderr):
        aliran.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except psycopg.OperationalError as e:
        raise SystemExit(f"Database di port {k.PG_PORT} tidak bisa dihubungi. Jalankan `python -m src klaster-mulai` "
                         f"(atau `docker compose up -d`), lalu ulangi perintah ini.\n{e}")
    finally:
        gudang.tutup()
