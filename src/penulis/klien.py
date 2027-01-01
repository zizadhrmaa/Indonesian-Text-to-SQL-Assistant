"""Pemanggil model: Claude lewat SDK resmi, Qwen lewat Ollama lokal."""
import time
from dataclasses import dataclass

import anthropic
import httpx

from .. import konfigurasi as k


class GangguanLayanan(Exception):
    """Jaringan, kuota, atau server bermasalah. Tidak dicatat sebagai kesalahan model; coba lagi nanti."""


@dataclass
class Balasan:
    teks: str
    token_masuk: int
    token_keluar: int  # untuk Claude sudah termasuk token berpikir
    milidetik: int | None
    masalah: str | None = None  # terisi kalau balasan tidak utuh: max_tokens, refusal, ...


@dataclass(frozen=True)
class Model:
    nama: str
    versi: str
    pemeriksa: str  # K3: harus model lain
    harga_masuk: float = 0  # US$ per 1 juta token
    harga_keluar: float = 0

    @property
    def lokal(self) -> bool:
        return self.nama == "qwen"

    @property
    def pengaturan(self) -> dict:
        if self.lokal:
            return {"model": self.versi, "suhu_utama": 0, "suhu_ulangan": 0.7, "num_ctx": 8192, "num_predict": 2048}
        return {"model": self.versi, "effort": "medium", "max_tokens": 16000}

    def biaya(self, masuk: int, keluar: int, batch: bool = False) -> float:
        return (masuk * self.harga_masuk + keluar * self.harga_keluar) / 1e6 * (0.5 if batch else 1)


# Harga resmi per 31 Desember 2026. Periksa lagi sebelum putaran penuh:
# https://platform.claude.com/docs/en/about-claude/pricing
MODEL = {
    "qwen": Model("qwen", k.MODEL_QWEN, "sonnet"),
    "haiku": Model("haiku", "claude-haiku-5-5", "sonnet", 0.10, 0.50),
    "sonnet": Model("sonnet", "claude-sonnet-5-6", "haiku", 2.00, 10.00),
}

_claude: anthropic.Anthropic | None = None


def claude() -> anthropic.Anthropic:
    global _claude
    if _claude is None:
        _claude = anthropic.Anthropic(max_retries=5)
    return _claude


def isi_permintaan(m: Model, sistem: str, pengguna: str, bentuk: dict) -> dict:
    """Parameter Messages API, dipakai bersama oleh panggilan langsung dan Batch API.

    - temperature tidak dikirim karena model Claude saat ini menolaknya.
    - fallbacks sengaja tidak dipakai: kalau Sonnet menolak lalu dijawab model lain, perbandingan model rusak.
    """
    p = m.pengaturan
    return {"model": m.versi, "max_tokens": p["max_tokens"], "system": sistem,
            "messages": [{"role": "user", "content": pengguna}],
            "output_config": {"effort": p["effort"], "format": {"type": "json_schema", "schema": bentuk}}}


def baca_pesan(pesan, milidetik: int | None = None) -> Balasan:
    teks = "".join(b.text for b in pesan.content if b.type == "text")
    masalah = None if pesan.stop_reason == "end_turn" else str(pesan.stop_reason)
    return Balasan(teks, pesan.usage.input_tokens, pesan.usage.output_tokens, milidetik, masalah)


def _tanya_claude(m: Model, sistem: str, pengguna: str, bentuk: dict) -> Balasan:
    mulai = time.perf_counter()
    try:
        pesan = claude().messages.create(**isi_permintaan(m, sistem, pengguna, bentuk))
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise SystemExit(f"Claude menolak kredensial: {e.message}") from e
    except (anthropic.BadRequestError, anthropic.NotFoundError) as e:
        raise SystemExit(f"Permintaan ke {m.versi} tidak valid, perbaiki kodenya: {e.message}") from e
    except anthropic.APIStatusError as e:  # 429 dan 5xx, setelah SDK mencoba ulang
        raise GangguanLayanan(f"{e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise GangguanLayanan(str(e)) from e
    return baca_pesan(pesan, round((time.perf_counter() - mulai) * 1000))


def _tanya_ollama(m: Model, sistem: str, pengguna: str, bentuk: dict, percobaan: int) -> Balasan:
    p = m.pengaturan
    mulai = time.perf_counter()
    try:
        r = httpx.post(f"{k.OLLAMA_URL}/api/chat", timeout=900, json={
            "model": m.versi, "stream": False, "format": bentuk, "keep_alive": "30m",
            "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": pengguna}],
            # num_ctx ditulis eksplisit: kalau prompt melebihi batas bawaan, Ollama memotongnya diam-diam.
            "options": {"temperature": p["suhu_ulangan"] if percobaan else p["suhu_utama"], "seed": percobaan,
                        "num_ctx": p["num_ctx"], "num_predict": p["num_predict"]}})
        r.raise_for_status()
        d = r.json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise SystemExit(f"Model {m.versi} belum ada. Jalankan `ollama pull {m.versi}`.") from e
        raise GangguanLayanan(str(e)) from e
    except (httpx.HTTPError, ValueError) as e:
        raise GangguanLayanan(f"Ollama tidak menjawab di {k.OLLAMA_URL}: {e}") from e
    masalah = None if d.get("done_reason", "stop") == "stop" else str(d.get("done_reason"))
    return Balasan(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0),
                   round((time.perf_counter() - mulai) * 1000), masalah)


def tanya(m: Model, sistem: str, pengguna: str, bentuk: dict, percobaan: int = 0) -> Balasan:
    if m.lokal:
        return _tanya_ollama(m, sistem, pengguna, bentuk, percobaan)
    return _tanya_claude(m, sistem, pengguna, bentuk)


def pastikan_siap(m: Model) -> None:
    """Pemeriksaan gratis sebelum pengujian panjang: layanan hidup, kredensial benar, model tersedia."""
    if m.lokal:
        try:
            ada = [x["name"] for x in httpx.get(f"{k.OLLAMA_URL}/api/tags", timeout=5).json()["models"]]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            raise SystemExit(f"Ollama tidak berjalan di {k.OLLAMA_URL}. Pasang dari https://ollama.com, lalu "
                             f"`ollama pull {m.versi}`. Atau lewati dulu dengan --model haiku,sonnet.") from e
        if not {m.versi, f"{m.versi}:latest"} & set(ada):
            raise SystemExit(f"Model {m.versi} belum ada. Jalankan `ollama pull {m.versi}`.")
        return
    try:
        claude().models.retrieve(m.versi)
    except (anthropic.AnthropicError, TypeError) as e:
        raise SystemExit(f"Claude ({m.versi}) belum bisa dipakai: {e}\n"
                         "Masuk dengan `ant auth login`, atau isi ANTHROPIC_API_KEY di .env.") from e
