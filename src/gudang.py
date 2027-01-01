"""Akses ke warehouse hasil uji (schema evaluasi)."""
import re
from functools import lru_cache

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import basisdata, konfigurasi as k
from .evaluasi.banding import cocok
from .pelaksana.jalankan import jalankan
from .soal import bank

SKEMA = "evaluasi"


def pakai_simulasi() -> None:
    global SKEMA
    SKEMA = "evaluasi_simulasi"


def sql_berkas(nama: str) -> str:
    return re.sub(r"\bevaluasi\b", SKEMA, (k.AKAR / "sql" / nama).read_text(encoding="utf-8"))


def _atur(c) -> None:
    c.row_factory = dict_row
    c.execute(f"SET search_path = {SKEMA}")
    c.commit()


_semua_kolam: list[ConnectionPool] = []


@lru_cache
def _kolam(skema: str) -> ConnectionPool:
    basisdata.admin().close()  # gagal cepat kalau database mati; kolam koneksi sendiri menunggu 30 detik
    kolam = ConnectionPool(kwargs=basisdata.kwargs_admin(), min_size=1, max_size=8, configure=_atur, open=True)
    _semua_kolam.append(kolam)
    return kolam


def hubung():
    """Pakai dengan `with`: transaksi disimpan kalau berhasil dan dibatalkan kalau terjadi kesalahan."""
    return _kolam(SKEMA).connection()


def tutup() -> None:
    while _semua_kolam:
        _semua_kolam.pop().close()
    _kolam.cache_clear()


def siapkan() -> None:
    with basisdata.admin() as c:
        c.execute(sql_berkas("skema_evaluasi.sql"))
        c.execute((k.AKAR / "sql/izin_pembaca.sql").read_text(encoding="utf-8"))


def model_id(nama: str, versi_prompt: str, versi_model: str, pengaturan: dict) -> int:
    with hubung() as c:
        c.execute("INSERT INTO dim_model (nama, versi_prompt, versi_model, pengaturan) VALUES (%s,%s,%s,%s) "
                  "ON CONFLICT (nama, versi_prompt) DO NOTHING", (nama, versi_prompt, versi_model, Jsonb(pengaturan)))
        return c.execute("SELECT model_id FROM dim_model WHERE nama=%s AND versi_prompt=%s",
                         (nama, versi_prompt)).fetchone()["model_id"]


def _isi_kunci(baris) -> list:
    return [[b["arti"], b["sql_kunci"], b["sql_pembanding"]] for b in baris]


def muat_soal(alasan: str | None = None, bagian: str | None = None) -> None:
    """Menyalin bank soal ke warehouse. bagian="latihan" cukup untuk Milestone 1, tanpa data BPS.

    Kunci soal yang sudah dijawab hanya bisa berubah dengan alasan."""
    if keluhan := bank.masalah():
        raise SystemExit("Bank soal bermasalah:\n- " + "\n- ".join(keluhan))
    lipatan = bank.lipatan()
    berubah = []
    with hubung() as c:
        lama = {b["soal_id"]: b for b in c.execute("SELECT * FROM dim_soal")}
        dijawab = {b["soal_id"] for b in c.execute("SELECT DISTINCT soal_id FROM fakta_jawaban")}
        for s in bank.pilih(bagian):
            kini = {"soal_id": s.id, "keluarga": s.keluarga, "basis_data": s.basis_data, "jenis": s.jenis,
                    "harapan": s.harapan, "tanya_id": s.tanya_id, "tanya_en": s.tanya_en, "bagian": s.bagian,
                    "lipatan": lipatan.get(s.id), "urut": s.urut}
            sebelum = lama.get(s.id)
            if sebelum and s.id in dijawab and any(sebelum[x] != kini[x] for x in ("tanya_id", "tanya_en", "bagian")):
                raise SystemExit(f"{s.id}: pertanyaannya berubah padahal sudah dijawab model. Buat ID soal baru.")
            c.execute("""INSERT INTO dim_soal VALUES (%(soal_id)s,%(keluarga)s,%(basis_data)s,%(jenis)s,%(harapan)s,
                         %(tanya_id)s,%(tanya_en)s,%(bagian)s,%(lipatan)s,%(urut)s)
                         ON CONFLICT (soal_id) DO UPDATE SET keluarga=EXCLUDED.keluarga, jenis=EXCLUDED.jenis,
                         harapan=EXCLUDED.harapan, tanya_id=EXCLUDED.tanya_id, tanya_en=EXCLUDED.tanya_en,
                         bagian=EXCLUDED.bagian, lipatan=EXCLUDED.lipatan, urut=EXCLUDED.urut""", kini)
            tersimpan = _isi_kunci(c.execute("SELECT * FROM dim_kunci WHERE soal_id=%s ORDER BY tafsir", (s.id,)).fetchall())
            baru = [[q.arti, q.sql, q.pembanding] for q in s.kunci]
            sikap_berubah = bool(sebelum) and (sebelum["harapan"], sebelum["urut"]) != (s.harapan, s.urut)
            if tersimpan == baru and not sikap_berubah:
                continue
            if s.id in dijawab:
                if not alasan:
                    raise SystemExit(f"{s.id}: kuncinya berubah setelah pengujian. Ulangi dengan --alasan \"...\".")
                c.execute("INSERT INTO riwayat_kunci (soal_id, kunci_lama, kunci_baru, alasan) VALUES (%s,%s,%s,%s)",
                          (s.id, Jsonb({"harapan": sebelum["harapan"], "kunci": tersimpan}),
                           Jsonb({"harapan": s.harapan, "kunci": baru}), alasan))
                berubah.append(s.id)
            c.execute("DELETE FROM dim_kunci WHERE soal_id=%s", (s.id,))
            for i, q in enumerate(s.kunci, 1):
                h = jalankan(q.sql, s.basis_data)
                if h.status != "ada_hasil":
                    raise SystemExit(f"{s.id} tafsir {i}: kunci berstatus {h.status}. {h.pesan or ''}")
                c.execute("INSERT INTO dim_kunci VALUES (%s,%s,%s,%s,%s,%s)",
                          (s.id, i, q.arti, q.sql, q.pembanding, Jsonb(h.json())))
    if berubah:
        print(f"Kunci berubah: {', '.join(berubah)}. Semua jawaban dinilai ulang ({nilai_ulang()} berubah).")


def ambil_kunci() -> dict[str, tuple[list[dict], bool]]:
    with hubung() as c:
        urut = {b["soal_id"]: b["urut"] for b in c.execute("SELECT soal_id, urut FROM dim_soal")}
        kunci = {s: ([], u) for s, u in urut.items()}
        for b in c.execute("SELECT soal_id, hasil FROM dim_kunci ORDER BY soal_id, tafsir"):
            kunci[b["soal_id"]][0].append(b["hasil"])
    return kunci


def benar(kunci: dict, soal_id: str, hasil: dict | None) -> bool:
    daftar, urut = kunci[soal_id]
    return any(cocok(x, hasil, urut) for x in daftar)


def nilai_ulang() -> int:
    """Menilai ulang semua jawaban tersimpan tanpa memanggil model lagi."""
    kunci, ubah = ambil_kunci(), []
    with hubung() as c:
        for b in c.execute("SELECT soal_id, bahasa, model_id, percobaan, hasil, benar FROM fakta_jawaban WHERE hasil IS NOT NULL"):
            if (kini := benar(kunci, b["soal_id"], b["hasil"])) != b["benar"]:
                ubah.append((kini, b["soal_id"], b["bahasa"], b["model_id"], b["percobaan"]))
        c.cursor().executemany("UPDATE fakta_jawaban SET benar=%s WHERE soal_id=%s AND bahasa=%s AND model_id=%s AND percobaan=%s", ubah)
    return len(ubah)


def total_biaya() -> float:
    with hubung() as c:
        return float(c.execute("SELECT (SELECT coalesce(sum(biaya_usd),0) FROM fakta_jawaban) + "
                               "(SELECT coalesce(sum(biaya_usd),0) FROM fakta_pemeriksaan) AS t").fetchone()["t"])
