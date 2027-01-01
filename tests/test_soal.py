from src.penulis import prompt, simulasi
from src.penulis.klien import MODEL, Balasan
from src.penulis.uji import rencana, tafsirkan
from src.soal import bank


def test_bank_sesuai_rencana():
    """Jumlah per jenis, ID unik, keluarga tidak bocor antar lipatan maupun dari latihan ke uji."""
    assert bank.masalah() == []
    assert len(bank.semua()) == 200


def test_kunci_tidak_ikut_ke_prompt():
    for s in bank.semua():
        for bahasa in ("id", "en"):
            teks = "\n".join(prompt.penulis(s.publik(bahasa)))
            for rahasia in (s.id, f'"{s.keluarga}"', *[k.sql for k in s.kunci], *[k.pembanding for k in s.kunci], *[k.arti for k in s.kunci if k.arti]):
                assert rahasia not in teks.replace(s.tanya_id, "").replace(s.tanya_en, ""), s.id
    assert set(bank.semua()[0].publik("id").__dataclass_fields__) == {"basis_data", "bahasa", "tanya"}


def test_versi_prompt_ikut_berubah(monkeypatch):
    p = MODEL["haiku"].pengaturan
    lama = prompt.versi_penulis(p)
    assert prompt.versi_penulis(p | {"effort": "low"}) != lama
    monkeypatch.setattr(prompt, "ATURAN_PENULIS", prompt.ATURAN_PENULIS + " ")
    assert prompt.versi_penulis(p) != lama


def test_balasan_rusak_menjadi_error():
    def t(teks, masalah=None):
        return tafsirkan(Balasan(teks, 1, 1, 1, masalah))[0]
    assert t('{"balasan": "SQL", "isi": "SELECT 1"}') == "SQL"
    for rusak in ("", "SELECT 1", "[]", "null", '{"balasan": "LAIN", "isi": "x"}', '{"balasan": "SQL", "isi": " "}', '{"balasan": "SQL"}'):
        assert t(rusak) == "ERROR", rusak
    assert t('{"balasan": "SQL", "isi": "SELECT 1"}', "max_tokens") == "ERROR"


def test_rencana_percobaan():
    r = rencana(bank.pilih("uji"), 5, True)
    assert len(r) == 160 * 7 == len({(s.id, b, p) for s, b, p in r})


def test_pemeriksa_berbeda_dari_penulis():
    assert all(m.pemeriksa != m.nama for m in MODEL.values())


def test_biaya_sesuai_perkiraan_spesifikasi():
    panggilan = 200 * 7
    assert round(panggilan * MODEL["haiku"].biaya(1000, 500), 2) == 0.49
    assert round(panggilan * MODEL["sonnet"].biaya(1000, 500), 2) == 9.80
    assert MODEL["sonnet"].biaya(1000, 500, batch=True) == MODEL["sonnet"].biaya(1000, 500) / 2


def test_model_tiruan_bisa_diulang():
    s = bank.pilih("uji")[0]
    a = [simulasi.tanya(MODEL["qwen"], *prompt.penulis(s.publik("id")), prompt.FORMAT_PENULIS).teks for _ in range(2)]
    assert a[0] == a[1]
