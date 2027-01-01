"""Semua pengaturan dibaca dari .env. Tidak ada kata sandi di dalam kode."""
import os
from pathlib import Path

from dotenv import load_dotenv

AKAR = Path(__file__).resolve().parent.parent
load_dotenv(AKAR / ".env")

# Variabel kosong di .env dianggap tidak diisi, supaya login lewat `ant auth login` tetap terbaca SDK.
if not os.environ.get("ANTHROPIC_API_KEY"):
    os.environ.pop("ANTHROPIC_API_KEY", None)

PG_HOST = os.environ.get("PG_HOST", "localhost")
PG_PORT = int(os.environ.get("PG_PORT", "5544"))
PG_DB = os.environ.get("PG_DB", "asisten_sql")
PG_ADMIN_USER = os.environ.get("PG_ADMIN_USER", "postgres")
PG_ADMIN_PASSWORD = os.environ.get("PG_ADMIN_PASSWORD", "")
PG_PEMBACA_PASSWORD = os.environ.get("PG_PEMBACA_PASSWORD", "")
AKUN_PEMBACA = "pembaca"

FOLDER_BPS = os.environ.get("FOLDER_BPS", "")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL_QWEN = os.environ.get("MODEL_QWEN", "qwen2.5-coder:7b")
BATAS_BIAYA_USD = float(os.environ.get("BATAS_BIAYA_USD", "30"))

FOLDER_UNDUHAN = AKAR / "data" / "unduhan"
FOLDER_KELUARAN = AKAR / "keluaran"
FOLDER_KLASTER = AKAR / ".pgdata"
