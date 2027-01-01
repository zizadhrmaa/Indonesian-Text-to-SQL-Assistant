"""K3: model lain memeriksa pertanyaan, SQL, dan hasilnya. Satu panggilan per jawaban utama."""
import json
from concurrent.futures import ThreadPoolExecutor

from .. import gudang
from ..penulis import klien, prompt
from ..penulis.klien import MODEL, GangguanLayanan
from ..penulis.uji import id_model, pagar_biaya
from ..soal import bank


def baca(b: klien.Balasan) -> dict:
    """Pemeriksa yang balasannya rusak dianggap tidak yakin sama sekali: skor 0."""
    try:
        if b.masalah:
            raise ValueError(b.masalah)
        d = json.loads(b.teks)
        return {"skor": min(max(float(d["skor"]) / 100, 0), 1), "banyak_arti": bool(d["banyak_arti"]),
                "tanya_balik": d["tanya_balik"] or None, "alasan": d["alasan"]}
    except (ValueError, KeyError, TypeError) as e:
        return {"skor": 0, "banyak_arti": False, "tanya_balik": None, "alasan": f"balasan pemeriksa tidak terbaca: {e}"}


def periksa(nama_model: list[str], bagian: str = "uji", tanya=klien.tanya) -> None:
    soal = {s.id: s for s in bank.pilih(bagian)}
    for nama in nama_model:
        m = MODEL[nama]
        p = MODEL[m.pemeriksa]
        assert p.nama != m.nama, "pemeriksa K3 harus berbeda dari penulis SQL"
        mid, versi = id_model(m), prompt.versi_pemeriksa(p.pengaturan)
        with gudang.hubung() as c:
            # Hasil kosong sudah ditahan K1, jadi tidak perlu membayar pemeriksaannya.
            antre = c.execute("""SELECT j.soal_id, j.sql_model, j.hasil FROM fakta_jawaban j
                                 WHERE j.model_id=%s AND j.bahasa='id' AND j.percobaan=0 AND j.status='ada_hasil'
                                 AND NOT EXISTS (SELECT 1 FROM fakta_pemeriksaan x WHERE x.soal_id=j.soal_id AND x.bahasa='id'
                                   AND x.model_id=j.model_id AND x.pemeriksa=%s AND x.versi_prompt=%s)
                                 ORDER BY 1""", (mid, p.nama, versi)).fetchall()
        antre = [b for b in antre if b["soal_id"] in soal]
        print(f"K3 {nama} diperiksa {p.nama}: {len(antre)} jawaban.")
        pagar_biaya(len(antre) * p.biaya(1800, 900))

        def kerjakan(b):
            sistem, pengguna = prompt.pemeriksa(soal[b["soal_id"]].publik("id"), b["sql_model"], b["hasil"])
            try:
                r = tanya(p, sistem, pengguna, prompt.FORMAT_PEMERIKSA)
            except GangguanLayanan as e:
                return str(e)
            d = baca(r)
            with gudang.hubung() as c:
                c.execute("""INSERT INTO fakta_pemeriksaan (soal_id, bahasa, model_id, pemeriksa, versi_prompt, skor, banyak_arti,
                             tanya_balik, alasan, token_masuk, token_keluar, milidetik, biaya_usd)
                             VALUES (%s,'id',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                          (b["soal_id"], mid, p.nama, versi, d["skor"], d["banyak_arti"], d["tanya_balik"], d["alasan"],
                           r.token_masuk, r.token_keluar, r.milidetik, p.biaya(r.token_masuk, r.token_keluar)))
            return None

        with ThreadPoolExecutor(4) as kolam:
            gagal = [g for g in kolam.map(kerjakan, antre) if g]
        if gagal:
            raise SystemExit(f"{len(gagal)} pemeriksaan terganggu ({gagal[0]}). Jalankan lagi untuk melanjutkan.")
