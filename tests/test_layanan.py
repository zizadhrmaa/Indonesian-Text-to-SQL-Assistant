"""Jalur Claude, Batch API, dan Ollama terhadap server tiruan. Tidak ada panggilan jaringan sungguhan."""
import dataclasses
import json

import anthropic
import httpx
import httpx2
import pytest

from src import basisdata, gudang, konfigurasi as k
from src.penulis import klien, prompt, uji
from src.penulis.klien import MODEL, Balasan, GangguanLayanan
from src.soal import bank

JAWAB = json.dumps({"balasan": "SQL", "isi": "SELECT count(*) FROM dim_station"})


def pesan(teks=JAWAB, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "stop_reason": stop, "stop_sequence": None,
            "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": teks}],
            "usage": {"input_tokens": 1000, "output_tokens": 500}}


@pytest.fixture
def server(monkeypatch):
    """Server tiruan. catatan["jawab"] bisa diganti per tes."""
    catatan = {"pesan": [], "batch": [], "jawab": lambda r: httpx2.Response(200, json=pesan())}

    def tangani(r):
        jalur = r.url.path
        if jalur == "/v1/messages":
            catatan["pesan"].append(json.loads(r.content))
            return catatan["jawab"](r)
        if r.method == "POST":
            catatan["batch"].append(json.loads(r.content))
        dasar = {"id": f"msgbatch_{len(catatan['batch'])}", "type": "message_batch", "created_at": "2027-01-01T00:00:00Z", "expires_at": "2027-01-02T00:00:00Z",
                 "processing_status": "ended", "results_url": "https://api.anthropic.com/v1/messages/batches/msgbatch_1/results",
                 "request_counts": {"processing": 0, "succeeded": 1, "errored": 0, "canceled": 0, "expired": 0}}
        if jalur.endswith("/results"):
            isi = catatan["batch"][-1]["requests"]
            baris = [{"custom_id": x["custom_id"], "result": {"type": "succeeded", "message": pesan()}} for x in isi[1:]]
            baris.append({"custom_id": isi[0]["custom_id"], "result": {"type": "expired"}})
            return httpx2.Response(200, text="\n".join(json.dumps(b) for b in baris))
        return httpx2.Response(200, json=dasar)

    monkeypatch.setattr(klien, "_claude", anthropic.Anthropic(api_key="tes", max_retries=0,
                        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(tangani))))
    return catatan


@pytest.fixture
def gudang_kosong(db, monkeypatch):
    """Schema sekali pakai dengan tiga soal latihan."""
    tiga = [s for s in bank.semua() if s.id in ("LB01", "LB28", "LB34")]
    monkeypatch.setattr(gudang, "SKEMA", "evaluasi_tes")
    monkeypatch.setattr(bank, "pilih", lambda bagian=None: tiga)
    monkeypatch.setattr(bank, "masalah", lambda: [])
    with basisdata.admin() as c:
        c.execute("DROP SCHEMA IF EXISTS evaluasi_tes CASCADE")
    gudang.siapkan()
    gudang.muat_soal()
    yield tiga
    gudang.tutup()
    with basisdata.admin() as c:
        c.execute("DROP SCHEMA evaluasi_tes CASCADE")


def hitung(sql="SELECT count(*) n FROM fakta_jawaban"):
    with gudang.hubung() as c:
        return c.execute(sql).fetchone()["n"]


def test_permintaan_claude(server):
    b = klien.tanya(MODEL["sonnet"], "sistem", "pertanyaan", prompt.FORMAT_PENULIS, percobaan=3)
    p = server["pesan"][0]
    assert p["model"] == "claude-sonnet-5-6" and p["output_config"]["format"]["type"] == "json_schema"
    assert not {"temperature", "top_p", "thinking", "fallbacks"} & set(p)
    assert (b.teks, b.token_masuk, b.token_keluar, b.masalah) == (JAWAB, 1000, 500, None)


def test_penolakan_dan_gangguan_dibedakan(server):
    server["jawab"] = lambda r: httpx2.Response(200, json=pesan("", "refusal"))
    b = klien.tanya(MODEL["haiku"], "s", "p", prompt.FORMAT_PENULIS)
    assert b.masalah == "refusal" and uji.tafsirkan(b)[0] == "ERROR"
    server["jawab"] = lambda r: httpx2.Response(529, json={"type": "error", "error": {"type": "overloaded_error", "message": "x"}})
    with pytest.raises(GangguanLayanan):
        klien.tanya(MODEL["haiku"], "s", "p", prompt.FORMAT_PENULIS)
    server["jawab"] = lambda r: httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "x"}})
    with pytest.raises(SystemExit):
        klien.tanya(MODEL["haiku"], "s", "p", prompt.FORMAT_PENULIS)


def test_permintaan_ollama(monkeypatch):
    kiriman = []

    def post(url, json, timeout):
        kiriman.append(json)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "message": {"content": JAWAB}, "done_reason": "stop", "prompt_eval_count": 900, "eval_count": 40})
    monkeypatch.setattr(httpx, "post", post)
    for percobaan in (0, 2):
        klien.tanya(MODEL["qwen"], "s", "p", prompt.FORMAT_PENULIS, percobaan)
    assert [x["options"]["temperature"] for x in kiriman] == [0, 0.7]
    assert kiriman[0]["format"] == prompt.FORMAT_PENULIS and kiriman[0]["options"]["num_ctx"] == 8192


def test_dilanjutkan_tanpa_membayar_ulang(gudang_kosong):
    m, tugas, panggilan = MODEL["haiku"], uji.rencana(gudang_kosong, 1, True), []

    def putus(m_, sistem, tanya, bentuk, percobaan=0):
        panggilan.append(tanya)
        if len(panggilan) > 4:
            raise GangguanLayanan("terputus")
        return Balasan(JAWAB, 1000, 500, 5)
    with pytest.raises(SystemExit, match="4 tersimpan"):
        uji.uji_langsung(m, tugas, putus)
    assert hitung() == 4
    panggilan.clear()
    baik = lambda *a: panggilan.append(a) or Balasan(JAWAB, 1000, 500, 5)
    uji.uji_langsung(m, tugas, baik)
    assert len(panggilan) == len(tugas) - 4 and hitung() == len(tugas)
    uji.uji_langsung(m, tugas, baik)
    assert len(panggilan) == len(tugas) - 4 and hitung() == len(tugas)


def test_batas_biaya(gudang_kosong, monkeypatch):
    monkeypatch.setattr(k, "BATAS_BIAYA_USD", 0.001)
    with pytest.raises(SystemExit, match="Dihentikan"):
        uji.uji_langsung(MODEL["sonnet"], uji.rencana(gudang_kosong, 5, True), lambda *a: pytest.fail("tidak boleh dipanggil"))


def test_batch_terputus_tidak_dikirim_dua_kali(gudang_kosong, server):
    m, tugas = MODEL["haiku"], uji.rencana(gudang_kosong, 0, False)
    uji.kirim_batch(m, tugas)
    uji.kirim_batch(m, tugas)  # program dijalankan lagi sebelum hasilnya diambil
    assert len(server["batch"]) == 1 and hitung() == 0
    assert uji.ambil_batch(m)
    assert hitung() == 2  # satu permintaan kedaluwarsa
    assert hitung("SELECT round(sum(biaya_usd) * 1000000)::int n FROM fakta_jawaban") == 2 * 175  # setengah harga
    uji.kirim_batch(m, tugas)
    assert [x["custom_id"] for x in server["batch"][1]["requests"]] == ["LB01-id-0"]


def test_perubahan_kunci_wajib_beralasan_lalu_dinilai_ulang(gudang_kosong, monkeypatch):
    m = MODEL["haiku"]
    uji.uji_langsung(m, [(gudang_kosong[0], "id", 0)], lambda *a: Balasan(JAWAB, 1, 1, 1))
    assert hitung("SELECT count(*) n FROM fakta_jawaban WHERE benar") == 1
    baru = dataclasses.replace(gudang_kosong[0], kunci=(bank.Kunci("SELECT 91", "SELECT 90 + 1"),))
    monkeypatch.setattr(bank, "pilih", lambda bagian=None: [baru])
    with pytest.raises(SystemExit, match="alasan"):
        gudang.muat_soal()
    gudang.muat_soal("Kunci lama keliru menghitung stasiun")
    assert hitung("SELECT count(*) n FROM fakta_jawaban WHERE benar") == 0
    assert hitung("SELECT count(*) n FROM riwayat_kunci") == 1
    diganti = dataclasses.replace(baru, tanya_id="Pertanyaan lain?")
    monkeypatch.setattr(bank, "pilih", lambda bagian=None: [diganti])
    with pytest.raises(SystemExit, match="ID soal baru"):
        gudang.muat_soal("alasan yang cukup panjang")
