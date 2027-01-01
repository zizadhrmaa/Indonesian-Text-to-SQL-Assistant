"""Menghitung keputusan semua penilai dan menyimpannya di fakta_keputusan."""
from collections import defaultdict

from .. import gudang
from ..evaluasi.banding import hasil_setara
from ..penulis import prompt
from ..penulis.klien import MODEL
from ..penulis.uji import id_model
from .keputusan import HUKUMAN, Jawaban, ambang_silang, pilih_ambang, putuskan


def kumpulkan(nama: str) -> tuple[int, list[Jawaban]]:
    m = MODEL[nama]
    p = MODEL[m.pemeriksa]
    mid, versi = id_model(m), prompt.versi_pemeriksa(p.pengaturan)
    with gudang.hubung() as c:
        ulangan = defaultdict(list)
        for b in c.execute("SELECT soal_id, status, hasil FROM fakta_jawaban WHERE model_id=%s AND bahasa='id' AND percobaan>0", (mid,)):
            ulangan[b["soal_id"]].append(b["hasil"] if b["status"] == "ada_hasil" else None)
        k3 = {b["soal_id"]: b for b in c.execute(
            "SELECT * FROM fakta_pemeriksaan WHERE model_id=%s AND bahasa='id' AND pemeriksa=%s AND versi_prompt=%s", (mid, p.nama, versi))}
        utama = c.execute("""SELECT j.soal_id, j.status, j.hasil, j.benar, s.keluarga, s.basis_data, s.lipatan, s.harapan
                             FROM fakta_jawaban j JOIN dim_soal s USING (soal_id)
                             WHERE j.model_id=%s AND j.bahasa='id' AND j.percobaan=0 AND s.bagian='uji' ORDER BY 1""", (mid,)).fetchall()
        jumlah = c.execute("SELECT count(*) n FROM dim_soal WHERE bagian='uji'").fetchone()["n"]
    if len(utama) != jumlah:
        raise SystemExit(f"{nama}: baru {len(utama)} dari {jumlah} soal uji yang dijawab. Penilai harus dinilai pada soal yang sama.")
    daftar = []
    for b in utama:
        skor2 = skor3 = 0.0
        arti = False
        if b["status"] == "ada_hasil":
            if len(ulangan[b["soal_id"]]) != 5:
                raise SystemExit(f"{nama} {b['soal_id']}: ulangan belum lengkap untuk K2.")
            if b["soal_id"] not in k3:
                raise SystemExit(f"{nama} {b['soal_id']}: belum diperiksa K3. Jalankan `python -m src periksa-k3`.")
            skor2 = sum(hasil_setara(b["hasil"], u) for u in ulangan[b["soal_id"]]) / 5
            skor3, arti = k3[b["soal_id"]]["skor"], k3[b["soal_id"]]["banyak_arti"]
        daftar.append(Jawaban(b["soal_id"], b["keluarga"], b["basis_data"], b["lipatan"], b["harapan"],
                              b["status"], b["benar"], skor2, skor3, arti))
    return mid, daftar


def putuskan_semua(nama_model: list[str]) -> None:
    for nama in nama_model:
        mid, daftar = kumpulkan(nama)
        buoy, bps = ([j for j in daftar if j.basis_data == b] for b in ("buoy", "bps"))
        baris = []
        for c in HUKUMAN:
            for penilai in ("K0", "K1", "K2", "K3", "TOLAK"):
                berambang = penilai in ("K2", "K3")
                silang = ambang_silang(daftar, penilai, c) if berambang else {}
                pindah = pilih_ambang(buoy, penilai, c) if berambang else None  # E5
                for skenario, isi in (("silang5", daftar), ("buoy_ke_bps", bps)):
                    for j in isi:
                        a = silang.get(j.lipatan) if skenario == "silang5" else pindah
                        kep, yakin = putuskan(j, penilai, a)
                        baris.append((j.soal_id, "id", mid, penilai, skenario, c, yakin, a, kep))
        with gudang.hubung() as k:  # keputusan adalah data turunan: ditulis ulang utuh dalam satu transaksi
            k.execute("DELETE FROM fakta_keputusan WHERE model_id=%s", (mid,))
            k.cursor().executemany("""INSERT INTO fakta_keputusan (soal_id, bahasa, model_id, penilai, skenario, hukuman,
                                      keyakinan, ambang, keputusan) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""", baris)
        print(f"{nama}: {len(baris)} keputusan disimpan.")
