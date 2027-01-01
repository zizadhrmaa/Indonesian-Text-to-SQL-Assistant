"""Membandingkan hasil query dengan kunci.

Aturan spesifikasi: jumlah baris sama, semua nilai kunci ada di baris yang sesuai, kolom tambahan
boleh, selisih angka paling besar 0,2%, urutan hanya diperiksa kalau diminta.

Dua pengetatan yang disengaja (lihat docs/keputusan.md):
- Bilangan bulat dibandingkan persis. Dengan toleransi 0,2%, tahun 2024 akan dianggap sama dengan 2025.
- Satu kolom kunci harus dipetakan ke kolom model yang sama di semua baris.
"""
import re

TOLERANSI = 0.002
_TANGGAL = re.compile(r"\d{4}-\d\d-\d\d")


def _angka(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _ke_angka(v):
    if _angka(v):
        return v
    if isinstance(v, str):
        try:
            return float(v) if "." in v else int(v)
        except ValueError:
            pass
    return None


def nilai_sama(kunci, nilai) -> bool:
    if kunci is None or nilai is None:
        return kunci is nilai
    if isinstance(kunci, bool) or isinstance(nilai, bool):
        return kunci is nilai
    if _angka(kunci):
        n = _ke_angka(nilai)
        if n is None or n != n:
            return False
        if isinstance(kunci, int) and float(n).is_integer():
            return kunci == n
        return abs(n - kunci) <= TOLERANSI * abs(kunci) * (1 + 1e-9) + 1e-9  # kelonggaran kecil untuk pembulatan float
    a, b = str(kunci).strip().casefold(), str(nilai).strip().casefold()
    if _TANGGAL.fullmatch(a) and _TANGGAL.match(b):
        return a == b[:10]  # kunci berupa tanggal; model boleh mengembalikan tanggal beserta jamnya
    return a == b


def _baris_cocok(kunci, baris, peta, urut) -> bool:
    def cocok(i, j):
        return all(nilai_sama(kunci[i][a], baris[j][b]) for a, b in enumerate(peta))

    if urut:
        return all(cocok(i, i) for i in range(len(kunci)))
    # Pencocokan bipartit: satu baris model hanya boleh dipakai untuk satu baris kunci.
    pasangan = {}

    def cari(i, dilihat):
        for j in range(len(baris)):
            if j not in dilihat and cocok(i, j):
                dilihat.add(j)
                if j not in pasangan or cari(pasangan[j], dilihat):
                    pasangan[j] = i
                    return True
        return False

    return all(cari(i, set()) for i in range(len(kunci)))


def cocok(kunci: dict, hasil: dict | None, urut: bool = False) -> bool:
    """kunci dan hasil berbentuk {"kolom", "baris", "terpotong"} dari pelaksana.Hasil.json()."""
    if hasil is None or hasil.get("terpotong") or len(kunci["baris"]) != len(hasil["baris"]):
        return False
    k, b = kunci["baris"], hasil["baris"]
    if not k:
        return True
    lebar_k, lebar_b = len(k[0]), len(b[0])
    if lebar_k > lebar_b:
        return False
    calon = [[j for j in range(lebar_b) if all(any(nilai_sama(x[i], y[j]) for y in b) for x in k)]
             for i in range(lebar_k)]

    def susun(peta):
        if len(peta) == lebar_k:
            return _baris_cocok(k, b, peta, urut)
        return any(susun(peta + [j]) for j in calon[len(peta)] if j not in peta)

    return susun([])


def hasil_setara(a: dict | None, b: dict | None) -> bool:
    """Dipakai K2: apakah dua jawaban model sama? Tidak memakai kunci maupun keterangan soal."""
    if a is None or b is None or len(a["baris"]) != len(b["baris"]):
        return False

    def bulat(h):
        return sorted(repr([round(v, 6) if isinstance(v, float) else v for v in x]) for x in h["baris"])

    if bulat(a) == bulat(b):
        return a.get("terpotong") == b.get("terpotong")
    if len(a["baris"]) > 200 or max(len(a["kolom"]), len(b["kolom"])) > 8:
        return False  # terlalu besar untuk dicocokkan kolom demi kolom; dianggap berbeda
    return cocok(a, b) or cocok(b, a)
