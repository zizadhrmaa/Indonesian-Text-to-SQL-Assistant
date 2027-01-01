"""Pengujian model yang bisa dilanjutkan. Baris yang sudah ada di warehouse tidak pernah dikirim ulang."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import islice

from psycopg.types.json import Jsonb

from .. import gudang, konfigurasi as k
from ..pelaksana.jalankan import Hasil, bersihkan, jalankan
from ..soal import bank, periksa
from . import klien, prompt
from .klien import MODEL, Balasan, GangguanLayanan, Model

PERKIRAAN_TOKEN = (1500, 1200)  # dipakai pagar biaya sebelum ada data pemakaian nyata


def id_model(m: Model) -> int:
    return gudang.model_id(m.nama, prompt.versi_penulis(m.pengaturan), m.versi, m.pengaturan)


def rencana(soal: list[bank.Soal], ulangan: int, inggris: bool) -> list[tuple[bank.Soal, str, int]]:
    """Percobaan 0 untuk semua soal didahulukan, supaya hasil sebagian pun sudah bisa dibaca."""
    tugas = [(s, "id", 0) for s in soal] + ([(s, "en", 0) for s in soal] if inggris else [])
    return tugas + [(s, "id", p) for p in range(1, ulangan + 1) for s in soal]


def _sisa(mid: int, tugas: list) -> list:
    with gudang.hubung() as c:
        ada = {(b["soal_id"], b["bahasa"], b["percobaan"])
               for b in c.execute("SELECT soal_id, bahasa, percobaan FROM fakta_jawaban WHERE model_id=%s", (mid,))}
        for b in c.execute("SELECT isi FROM antrian_batch WHERE model_id=%s AND NOT selesai", (mid,)):
            ada |= {_urai(x) for x in b["isi"]}
    return [t for t in tugas if (t[0].id, t[1], t[2]) not in ada]


def _urai(kode: str) -> tuple[str, str, int]:
    soal, bahasa, percobaan = kode.split("-")
    return soal, bahasa, int(percobaan)


def tafsirkan(b: Balasan) -> tuple[str, str]:
    """(jenis balasan, isi). Balasan rusak menjadi ERROR: itu kegagalan model, bukan gangguan layanan."""
    if b.masalah:
        return "ERROR", f"balasan tidak utuh: {b.masalah}"
    try:
        d = json.loads(b.teks)
        jenis, isi = d["balasan"], d["isi"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return "ERROR", "balasan tidak sesuai format"
    if jenis not in ("SQL", "TANYA", "TOLAK") or not isinstance(isi, str) or not isi.strip():
        return "ERROR", "balasan tidak sesuai format"
    return jenis, isi.strip()


def simpan(m: Model, mid: int, soal: bank.Soal, bahasa: str, percobaan: int, b: Balasan, kunci: dict, batch=False) -> str:
    jenis, isi = tafsirkan(b)
    sql = teks = None
    if jenis == "SQL":
        sql = bersihkan(isi)
        h = jalankan(sql, soal.basis_data)
    else:
        h = Hasil({"TANYA": "bertanya", "TOLAK": "menolak", "ERROR": "error"}[jenis], pesan=isi if jenis == "ERROR" else None)
        teks = b.teks if jenis == "ERROR" else isi
    ada_hasil = h.status in ("ada_hasil", "kosong")
    hasil = h.json() if ada_hasil else None
    with gudang.hubung() as c:
        c.execute("""INSERT INTO fakta_jawaban (soal_id, bahasa, model_id, percobaan, sql_model, balasan, status, pesan_error,
                     hasil, benar, token_masuk, token_keluar, milidetik, milidetik_query, biaya_usd)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                  (soal.id, bahasa, mid, percobaan, sql, teks, h.status, h.pesan, Jsonb(hasil) if ada_hasil else None,
                   gudang.benar(kunci, soal.id, hasil) if ada_hasil else None, b.token_masuk, b.token_keluar,
                   b.milidetik, h.milidetik if sql else None, m.biaya(b.token_masuk, b.token_keluar, batch)))
    return h.status


def _biaya_per_panggilan(m: Model, mid: int) -> float:
    with gudang.hubung() as c:
        b = c.execute("SELECT avg(token_masuk) a, avg(token_keluar) b FROM fakta_jawaban WHERE model_id=%s", (mid,)).fetchone()
    return m.biaya(float(b["a"] or PERKIRAAN_TOKEN[0]), float(b["b"] or PERKIRAAN_TOKEN[1]))


def pagar_biaya(perkiraan: float) -> None:
    terpakai = gudang.total_biaya()
    if terpakai + perkiraan > k.BATAS_BIAYA_USD:
        raise SystemExit(f"Dihentikan: terpakai US${terpakai:.2f}, tahap ini kira-kira US${perkiraan:.2f}, "
                         f"batasnya US${k.BATAS_BIAYA_USD:.2f}. Ubah BATAS_BIAYA_USD di .env kalau memang disengaja.")


def uji_langsung(m: Model, tugas: list, tanya=klien.tanya) -> None:
    mid = id_model(m)
    sisa = _sisa(mid, tugas)
    print(f"{m.nama}: {len(tugas) - len(sisa)} sudah ada, {len(sisa)} dikerjakan.")
    if not sisa:
        return
    pagar_biaya(len(sisa) * _biaya_per_panggilan(m, mid))
    kunci, gagal, selesai = gudang.ambil_kunci(), [], 0

    def kerjakan(t):
        s, bahasa, percobaan = t
        sistem, pengguna = prompt.penulis(s.publik(bahasa))
        return simpan(m, mid, s, bahasa, percobaan, tanya(m, sistem, pengguna, prompt.FORMAT_PENULIS, percobaan), kunci)

    with ThreadPoolExecutor(1 if m.lokal and tanya is klien.tanya else 4) as kolam:
        antre = iter(sisa)
        berjalan = {kolam.submit(kerjakan, t): t for t in islice(antre, 8)}
        while berjalan:
            f = next(as_completed(berjalan))
            t = berjalan.pop(f)
            try:
                f.result()
                selesai += 1
            except GangguanLayanan as e:
                gagal.append((t[0].id, str(e)))
                if len(gagal) >= 10:
                    antre = iter(())  # layanan jelas sedang bermasalah; jangan habiskan sisa antrean
            if selesai and selesai % 20 == 0:
                print(f"  {selesai}/{len(sisa)}", end="\r", flush=True)
            if m.harga_keluar and selesai % 25 == 0:
                pagar_biaya(0)
            for t in islice(antre, 1):
                berjalan[kolam.submit(kerjakan, t)] = t
    if gagal:
        raise SystemExit(f"{m.nama}: {selesai} tersimpan, {len(gagal)} terganggu (contoh {gagal[0]}). "
                         "Jalankan perintah yang sama untuk melanjutkan.")


# ---------------------------------------------------------------- Batch API: setengah harga, hasil paling lambat 24 jam

def kirim_batch(m: Model, tugas: list) -> None:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    mid = id_model(m)
    sisa = _sisa(mid, tugas)
    if not sisa:
        return
    pagar_biaya(len(sisa) * _biaya_per_panggilan(m, mid) / 2)
    permintaan = []
    for s, bahasa, percobaan in sisa:
        sistem, pengguna = prompt.penulis(s.publik(bahasa))
        permintaan.append(Request(custom_id=f"{s.id}-{bahasa}-{percobaan}", params=MessageCreateParamsNonStreaming(
            **klien.isi_permintaan(m, sistem, pengguna, prompt.FORMAT_PENULIS))))
    batch = klien.claude().messages.batches.create(requests=permintaan)
    try:
        with gudang.hubung() as c:
            c.execute("INSERT INTO antrian_batch (batch_id, model_id, isi) VALUES (%s,%s,%s)",
                      (batch.id, mid, Jsonb([p["custom_id"] for p in permintaan])))
    except Exception:
        # Batch ini tetap ditagih; ID-nya harus sampai ke layar supaya bisa dicatat manual.
        print(f"PENTING: batch {batch.id} terkirim tetapi gagal dicatat di antrian_batch.", file=sys.stderr)
        raise
    print(f"{m.nama}: {len(permintaan)} permintaan dikirim sebagai {batch.id}.")


def ambil_batch(m: Model, tunggu: bool = True) -> bool:
    """Mengambil hasil batch yang sudah dikirim. Mengembalikan True kalau tidak ada lagi yang ditunggu."""
    mid, kunci = id_model(m), gudang.ambil_kunci()
    soal = {s.id: s for s in bank.semua()}
    with gudang.hubung() as c:
        antre = [b["batch_id"] for b in c.execute("SELECT batch_id FROM antrian_batch WHERE model_id=%s AND NOT selesai", (mid,))]
    for bid in antre:
        while (status := klien.claude().messages.batches.retrieve(bid)).processing_status != "ended":
            print(f"{m.nama} {bid}: {status.request_counts.processing} masih diproses")
            if not tunggu:
                return False
            time.sleep(60)
        gagal = 0
        for r in klien.claude().messages.batches.results(bid):
            if r.result.type != "succeeded":  # errored/expired/canceled tidak ditagih; akan masuk rencana lagi
                gagal += 1
                continue
            sid, bahasa, percobaan = _urai(r.custom_id)
            simpan(m, mid, soal[sid], bahasa, percobaan, klien.baca_pesan(r.result.message), kunci, batch=True)
        with gudang.hubung() as c:
            c.execute("UPDATE antrian_batch SET selesai=true WHERE batch_id=%s", (bid,))
        print(f"{m.nama} {bid}: selesai, {gagal} perlu diulang.")
    return True


def uji(bagian: str, nama_model: list[str], ulangan: int = 5, inggris: bool = True, batch: bool = False,
        izinkan_usulan: bool = False, tanya=klien.tanya) -> None:
    soal = bank.pilih(bagian)
    if bagian == "uji" and tanya is klien.tanya:
        if not prompt.sudah_beku():
            raise SystemExit("Prompt belum dibekukan atau berubah setelah dibekukan. "
                             "Selesaikan perbaikan dengan soal latihan, lalu `python -m src bekukan-prompt`.")
        belum = periksa.belum_diperiksa(soal)
        if belum and not izinkan_usulan:
            raise SystemExit(f"{len(belum)} soal uji belum kamu sahkan (contoh {', '.join(belum[:5])}). "
                             "Jalankan `python -m src periksa-manual --bagian uji`.")
    tugas = rencana(soal, ulangan, inggris)
    for nama in nama_model:
        m = MODEL[nama]
        if batch and not m.lokal:
            ambil_batch(m)
            kirim_batch(m, tugas)
        else:
            uji_langsung(m, tugas, tanya)
    if batch:
        for nama in nama_model:
            if not MODEL[nama].lokal:
                ambil_batch(MODEL[nama])
