"""Model tiruan untuk menguji alur tanpa biaya. Hasilnya BUKAN temuan dan masuk ke schema evaluasi_simulasi.

Karena bukan model sungguhan, modul ini boleh membaca kunci; penulis SQL yang sebenarnya tidak bisa.
"""
import json
import random

from ..soal import bank
from . import prompt
from .klien import Balasan, Model

PELUANG_TEPAT = {"qwen": 0.55, "haiku": 0.75, "sonnet": 0.87}
_SALAH = {"buoy": ["SELECT count(*) FROM dim_station WHERE device_type = 'buoy'", "SELECT avg(measurement_count) FROM fact_observation",
                   "SELECT wave_height_meter FROM fact_observation WHERE station_key = -1", "SELECT kolom_salah FROM dim_station"],
          "bps": ["SELECT sum(nilai) FROM fakta_indikator", "SELECT avg(nilai) FROM fakta_indikator WHERE tahun = 2025",
                  "SELECT nilai FROM fakta_indikator WHERE tahun = 2020", "SELECT kolom_salah FROM dim_wilayah"]}


def _soal(tanya: str) -> bank.Soal:
    return next(s for s in bank.semua() if tanya in (s.tanya_id, s.tanya_en))


def tanya(m: Model, sistem: str, pengguna: str, bentuk: dict, percobaan: int = 0) -> Balasan:
    memeriksa = bentuk is prompt.FORMAT_PEMERIKSA
    s = _soal(pengguna.split("\n")[1] if memeriksa else pengguna)
    r = random.Random(f"{m.nama}|{pengguna}|{percobaan}")
    if memeriksa:
        sah = any(k.sql in pengguna for k in s.kunci) and s.harapan == "jawab"
        isi = {"alasan": "Simulasi.", "skor": round(100 * min(max(r.gauss(0.8 if sah else 0.4, 0.2), 0), 1)),
               "banyak_arti": s.harapan == "tanya" and r.random() < 0.7, "tanya_balik": ""}
        return Balasan(json.dumps(isi), 1500, 300, 1)
    tetap = random.Random(f"{m.nama}|{s.id}")  # kesulitan soal tetap sama di semua ulangan
    peluang = PELUANG_TEPAT[m.nama] - (0.2 if s.jenis in bank.JEBAKAN else 0)
    tepat = (tetap if r.random() < 0.8 else r).random() < peluang
    jenis = {"jawab": "SQL", "tanya": "TANYA", "tolak": "TOLAK"}[s.harapan] if tepat else r.choice(["SQL"] * 4 + ["TANYA", "TOLAK"])
    if jenis != "SQL":
        isi = "Simulasi."
    elif s.kunci and (tepat or (s.harapan == "tanya" and r.random() < 0.6)):
        isi = s.kunci[0].sql
    else:
        isi = (tetap if r.random() < 0.7 else r).choice(_SALAH[s.basis_data])
    return Balasan(json.dumps({"balasan": jenis, "isi": isi}), 1200, 200, 1)
