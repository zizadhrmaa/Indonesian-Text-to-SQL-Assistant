"""Pemeriksaan kunci: otomatis (kunci lawan pembanding) dan manual (oleh manusia, tanpa melihat kunci)."""
import datetime as dt
import json
import random
from concurrent.futures import ThreadPoolExecutor

from ..evaluasi.banding import cocok
from ..pelaksana.jalankan import jalankan
from . import bank

CATATAN = bank.FOLDER / "pemeriksaan.json"


def periksa_soal(s: bank.Soal) -> list[str]:
    keluhan, hasil = [], []
    for i, k in enumerate(s.kunci, 1):
        a, b = jalankan(k.sql, s.basis_data), jalankan(k.pembanding, s.basis_data)
        for nama, h in (("kunci", a), ("pembanding", b)):
            if h.status != "ada_hasil":
                keluhan.append(f"{s.id} tafsir {i}: {nama} berstatus {h.status} {h.pesan or ''}")
            elif h.terpotong:
                keluhan.append(f"{s.id} tafsir {i}: hasil {nama} terlalu panjang")
        if a.status == b.status == "ada_hasil" and not cocok(a.json(), b.json(), s.urut):
            keluhan.append(f"{s.id} tafsir {i}: kunci {a.baris[:3]} berbeda dengan pembanding {b.baris[:3]}")
        hasil.append(a.json())
    if s.harapan == "tanya" and not keluhan:
        # Kalau semua tafsir memberi jawaban yang sama, pertanyaannya tidak perlu ditanyakan balik.
        if all(cocok(hasil[0], h) for h in hasil[1:]):
            keluhan.append(f"{s.id}: semua tafsir memberi hasil yang sama, jadi tidak benar-benar ambigu")
    return keluhan


def periksa_semua(soal: list[bank.Soal]) -> list[str]:
    with ThreadPoolExecutor(6) as kolam:
        return [k for daftar in kolam.map(periksa_soal, soal) for k in daftar]


def catatan() -> dict:
    return json.loads(CATATAN.read_text(encoding="utf-8")) if CATATAN.exists() else {}


def belum_diperiksa(soal: list[bank.Soal]) -> list[str]:
    """Soal yang belum disahkan manusia, atau berubah setelah disahkan."""
    c = catatan()
    return [s.id for s in soal if c.get(s.id, {}).get("sidik") != s.sidik()]


def periksa_manual(bagian: str | None) -> None:
    """Pemeriksa menulis jawabannya sendiri dulu. Kunci baru ditampilkan setelah itu."""
    c = catatan()
    antre = [s for s in bank.pilih(bagian) if s.id in set(belum_diperiksa(bank.pilih(bagian)))]
    random.shuffle(antre)  # supaya jenis soal tidak tertebak dari urutannya
    print(f"{len(antre)} soal belum diperiksa. Ketik 'keluar' kapan saja; hasil tersimpan setiap soal.\n")
    for s in antre:
        print("=" * 70, f"\n[{s.basis_data}] {s.tanya_id}\n           {s.tanya_en}")
        sikap = input("Seharusnya jawab / tanya / tolak? ").strip().lower()
        if sikap == "keluar":
            return
        sama = sikap == s.harapan
        if sikap == "jawab":
            print("Tulis SQL-mu, akhiri dengan titik koma:")
            baris = []
            while not baris or not baris[-1].rstrip().endswith(";"):
                baris.append(input("  "))
            h = jalankan("\n".join(baris), s.basis_data)
            print("Hasilmu:", h.pesan or h.baris[:5])
            sama = sama and any(cocok(jalankan(k.sql, s.basis_data).json(), h.json(), s.urut) for k in s.kunci)
        print(f"\nHarapan bank soal: {s.harapan}")
        for k in s.kunci:
            print(f"- {k.arti or 'kunci'}: {jalankan(k.sql, s.basis_data).baris[:5]}\n  {k.sql}")
        print("COCOK dengan jawabanmu." if sama else "BERBEDA dengan jawabanmu.")
        putusan = input("Sahkan soal ini? (y = sah, n = perlu diperbaiki, keluar) ").strip().lower()
        if putusan == "keluar":
            return
        if putusan == "y":
            c[s.id] = {"sidik": s.sidik(), "tanggal": dt.date.today().isoformat(), "cocok_saat_buta": sama}
            CATATAN.write_text(json.dumps(dict(sorted(c.items())), indent=1) + "\n", encoding="utf-8", newline="\n")
        else:
            print(f"Perbaiki {s.id} di folder bank, lalu jalankan `python -m src periksa-kunci`.")
