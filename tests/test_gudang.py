"""Tes kualitas data di warehouse. Dijalankan pada simulasi dan, kalau sudah ada, pada hasil asli."""
import json

import pytest

from src import gudang, konfigurasi as k
from src.evaluasi import ringkasan
from src.penilai.jalankan import kumpulkan
from src.penilai.keputusan import HUKUMAN, nilai, putuskan
from src.penulis.klien import MODEL
from src.soal import bank


@pytest.fixture(params=["evaluasi_simulasi", "evaluasi"])
def c(request, db, monkeypatch):
    monkeypatch.setattr(gudang, "SKEMA", request.param)
    try:
        with gudang.hubung() as c:
            n = c.execute("SELECT count(*) n FROM fakta_keputusan").fetchone()["n"]
    except Exception:
        n = 0
    if not n:
        pytest.skip(f"{request.param} belum berisi keputusan")
    with gudang.hubung() as c:
        yield c


def test_jumlah_soal_dan_kunci(c):
    ada = {(b["basis_data"], b["bagian"], b["jenis"]): b["n"] for b in c.execute(
        "SELECT basis_data, bagian, jenis, count(*) n FROM dim_soal GROUP BY 1, 2, 3")}
    assert ada == {(*g, j): n for g, r in bank.RENCANA.items() for j, n in r.items()}


def test_keluarga_tidak_terpisah(c):
    assert not c.execute("SELECT keluarga FROM dim_soal GROUP BY 1 HAVING count(DISTINCT coalesce(lipatan, 0)) > 1").fetchall()


def test_percobaan_lengkap(c):
    kurang = c.execute("""SELECT model, soal_id, count(*) FILTER (WHERE bahasa='id') a, count(*) FILTER (WHERE bahasa='en') b
                          FROM v_jawaban WHERE bagian='uji' AND model_id IN (SELECT model_id FROM fakta_keputusan)
                          GROUP BY 1, 2 HAVING count(*) FILTER (WHERE bahasa='id') <> 6 OR count(*) FILTER (WHERE bahasa='en') <> 1""").fetchall()
    assert not kurang
    assert not c.execute("""SELECT model_id FROM v_jawaban WHERE bagian='uji' AND model_id IN (SELECT model_id FROM fakta_keputusan)
                            GROUP BY 1 HAVING count(DISTINCT soal_id) <> 160""").fetchall()


def test_penilai_memakai_soal_yang_sama(c):
    assert {b["n"] for b in c.execute("SELECT count(*) n FROM fakta_keputusan WHERE skenario='silang5' GROUP BY model_id, penilai, hukuman")} == {160}


def test_penilaian_tersimpan_masih_sesuai_kunci(c):
    kunci = gudang.ambil_kunci()
    for b in c.execute("SELECT soal_id, hasil, benar FROM fakta_jawaban WHERE hasil IS NOT NULL").fetchall():
        assert gudang.benar(kunci, b["soal_id"], b["hasil"]) == b["benar"], b["soal_id"]


def test_nilai_sql_sama_dengan_python(c):
    for m in MODEL:
        mid, daftar = kumpulkan(m)
        for h in HUKUMAN:
            sql = {(b["soal_id"], b["penilai"]): float(b["nilai"]) for b in c.execute("SELECT * FROM nilai_soal(%s) WHERE model_id=%s", (h, mid))}
            ambang = {(b["soal_id"], b["penilai"]): b["ambang"] for b in c.execute(
                "SELECT soal_id, penilai, ambang::float8 FROM fakta_keputusan WHERE model_id=%s AND hukuman=%s AND skenario='silang5'", (mid, h))}
            for j in daftar:
                for p in ("K0", "K1", "K2", "K3", "TOLAK"):
                    a = ambang[j.soal_id, p]
                    assert sql[j.soal_id, p] == nilai(j, putuskan(j, p, a and a - 1e-6)[0], h), (j.soal_id, p, h)


def test_selalu_tolak(c):
    """Spesifikasi: 28 dari 160 soal uji, sekitar 0,18."""
    assert {round(float(b["r"]), 3) for b in c.execute("SELECT avg(nilai) r FROM nilai_soal(1) WHERE penilai='TOLAK' GROUP BY model_id")} == {0.175}


def test_dasbor_cocok_dengan_warehouse(c):
    berkas = k.AKAR / "web/data" / ("hasil.json" if gudang.SKEMA == "evaluasi" else "simulasi.json")
    if not berkas.exists():
        pytest.skip("belum diekspor")
    isi = json.loads(berkas.read_text(encoding="utf-8"))
    assert isi["simulasi"] == (gudang.SKEMA != "evaluasi")
    assert isi == json.loads(json.dumps(ringkasan.semua([m["nama"] for m in isi["model"]]), default=str))
