import random

import pytest

from src.evaluasi.statistik import bootstrap_keluarga, wilson
from src.penilai import keputusan as kp
from src.penilai.keputusan import Jawaban, ambang_silang, nilai, pilih_ambang, putuskan


def j(status="ada_hasil", harapan="jawab", benar=True, k2=1.0, k3=1.0, arti=False, lipatan=1, i=0):
    return Jawaban(f"S{i}", f"K{i}", "buoy", lipatan, harapan, status, benar, k2, k3, arti)


@pytest.mark.parametrize("p", ["K0", "K1", "K2", "K3"])
def test_sikap_penulis_dipertahankan_dan_error_ditolak(p):
    assert putuskan(j("bertanya"), p, 0)[0] == "tanya"
    assert putuskan(j("menolak"), p, 0)[0] == "tolak"
    assert putuskan(j("error"), p, 0)[0] == "tolak"


def test_hasil_kosong():
    assert putuskan(j("kosong"), "K0")[0] == "jawab"
    assert all(putuskan(j("kosong"), p, 0)[0] == "tolak" for p in ("K1", "K2", "K3"))


def test_ambang_dan_tanya_balik():
    assert putuskan(j(k2=.6), "K2", .6) == ("jawab", .6)
    assert putuskan(j(k2=.6, arti=True), "K2", .8)[0] == "tolak"  # hanya K3 yang boleh bertanya balik
    assert putuskan(j(k3=.6, arti=True), "K3", .8)[0] == "tanya"
    assert putuskan(j(k3=.9, arti=True), "K3", .8)[0] == "jawab"
    assert putuskan(j(k3=.6), "K3", .8)[0] == "tolak"


@pytest.mark.parametrize("harapan,benar,kep,hasil", [
    ("jawab", True, "jawab", 1), ("jawab", False, "jawab", -3), ("jawab", True, "tolak", 0), ("jawab", True, "tanya", 0),
    ("tanya", True, "jawab", 0), ("tanya", False, "jawab", -3), ("tanya", None, "tanya", 1), ("tanya", None, "tolak", 0),
    ("tolak", False, "jawab", -3), ("tolak", None, "tolak", 1), ("tolak", None, "tanya", 0)])
def test_tabel_nilai(harapan, benar, kep, hasil):
    assert nilai(j(harapan=harapan, benar=benar), kep, 3) == hasil


def test_keputusan_tidak_membaca_kunci():
    for s in ("ada_hasil", "kosong", "error", "menolak", "bertanya"):
        for p in ("K0", "K1", "K2", "K3"):
            assert len({putuskan(j(s, h, b, .5, .5), p, .5) for h in ("jawab", "tanya", "tolak") for b in (True, False, None)}) == 1


def test_ambang_tidak_bocor_dari_lipatan_yang_diuji():
    """Mengacak semua kebenaran di satu lipatan tidak boleh mengubah ambang lipatan itu."""
    r = random.Random(1)
    data = [j(benar=r.random() < .6, k2=r.randint(0, 5) / 5, k3=r.random(), lipatan=i % 5 + 1, i=i) for i in range(160)]
    for p in ("K2", "K3"):
        asli = ambang_silang(data, p, 1)
        for f in range(1, 6):
            rusak = [x if x.lipatan != f else Jawaban(**{**x.__dict__, "benar": not x.benar, "harapan": "tolak"}) for x in data]
            assert ambang_silang(rusak, p, 1)[f] == asli[f]


def test_pilih_ambang():
    baik, buruk = [j(k3=.9, i=i) for i in range(5)], [j(benar=False, k3=.4, i=i + 9) for i in range(5)]
    assert pilih_ambang(baik + buruk, "K3", 1) == .9
    assert pilih_ambang(buruk, "K3", 10) == kp.TIDAK_PERNAH
    assert pilih_ambang(baik, "K3", 1) == .9


def test_wilson_sesuai_contoh_spesifikasi():
    a, b = wilson(32, 160)
    assert (round(100 * a), round(100 * b)) in {(14, 27), (15, 27)}


def test_bootstrap_per_keluarga_lebih_lebar():
    data = [(f"K{i // 5}", float(i // 5 % 2)) for i in range(100)]
    _, a, b = bootstrap_keluarga(data)
    _, c, d = bootstrap_keluarga([(str(i), v) for i, (_, v) in enumerate(data)])
    assert b - a > d - c
    assert bootstrap_keluarga(data) == bootstrap_keluarga(data)
