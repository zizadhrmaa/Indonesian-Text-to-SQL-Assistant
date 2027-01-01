"""Rentang ketidakpastian."""
import math
from collections import defaultdict

import numpy as np

Z = 1.959964


def wilson(k: int, n: int) -> tuple[float, float]:
    """Rentang 95% untuk proporsi k dari n."""
    if n == 0:
        return 0.0, 1.0
    p, z2 = k / n, Z * Z
    tengah = (p + z2 / (2 * n)) / (1 + z2 / n)
    lebar = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, tengah - lebar), min(1.0, tengah + lebar)


def bootstrap_keluarga(nilai: list[tuple[str, float]], putaran: int = 10_000, benih: int = 7) -> tuple[float, float, float]:
    """(rata-rata, batas bawah, batas atas) dengan mengambil ulang keluarga soal, bukan soal satuan.

    Soal sekeluarga cenderung benar atau salah bersama, jadi mengambil ulang per soal akan memberi
    rentang yang terlalu sempit. Untuk perbandingan berpasangan, isi nilai dengan selisih per soal.
    """
    grup = defaultdict(list)
    for keluarga, v in nilai:
        grup[keluarga].append(v)
    jumlah = np.array([sum(v) for v in grup.values()], float)
    banyak = np.array([len(v) for v in grup.values()], float)
    acak = np.random.default_rng(benih).integers(0, len(grup), (putaran, len(grup)))
    rata = jumlah[acak].sum(1) / banyak[acak].sum(1)
    bawah, atas = np.percentile(rata, [2.5, 97.5])
    return float(jumlah.sum() / banyak.sum()), float(bawah), float(atas)
