import pytest

from src.evaluasi.banding import cocok, hasil_setara, nilai_sama


def h(*baris, terpotong=False):
    return {"kolom": [f"k{i}" for i in range(len(baris[0]) if baris else 0)], "baris": [list(b) for b in baris], "terpotong": terpotong}


@pytest.mark.parametrize("kunci,nilai,sama", [
    (100.0, 100.2, True), (100.0, 100.21, False), (-3.8, -3.8001, True), (0, 0, True), (0.0, 0.001, False),
    (2025, 2024, False), (2025, 2025.0, True), (573475, 573474, False), (90, "90", True), ("46006", 46006, True),
    (90, 90.1, True), ("Jawa Barat", "JAWA BARAT ", True), ("2026-07-10", "2026-07-10T01:50:00", True),
    ("2026-07-10", "2026-07-11", False), (None, None, True), (0, None, False), (1, True, False), (5.0, "lima", False),
])
def test_nilai(kunci, nilai, sama):
    assert nilai_sama(kunci, nilai) is sama


def test_kolom_tambahan_dan_urutan_kolom_boleh():
    assert cocok(h(["A", 1], ["B", 2]), h([2, "x", "B"], [1, "y", "A"]))


def test_jumlah_baris_harus_sama():
    assert not cocok(h(["A"]), h(["A"], ["B"]))
    assert not cocok(h(["A"], ["B"]), h(["A"]))


def test_nilai_tertukar_antarbaris_salah():
    assert not cocok(h(["A", 1], ["B", 2]), h(["A", 2], ["B", 1]))


def test_satu_baris_tidak_dipakai_dua_kali():
    assert not cocok(h(["A"], ["A"]), h(["A"], ["B"]))


def test_pemetaan_kolom_harus_konsisten():
    assert not cocok(h([1, 9], [2, 8]), h([1, 9], [8, 2]))


def test_urutan_hanya_kalau_diminta():
    assert cocok(h(["A"], ["B"]), h(["B"], ["A"]))
    assert not cocok(h(["A"], ["B"]), h(["B"], ["A"]), urut=True)


def test_hasil_terpotong_atau_tidak_ada_salah():
    assert not cocok(h([1]), h([1], terpotong=True))
    assert not cocok(h([1]), None)


def test_kesepakatan_k2():
    assert hasil_setara(h([1.0000001]), h([1.0]))
    assert hasil_setara(h(["A", 5]), h(["A"]))
    assert not hasil_setara(h([0]), h([90]))
    assert not hasil_setara(None, None)
