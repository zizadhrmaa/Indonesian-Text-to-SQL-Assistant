"""Bank soal: membaca TOML, memeriksa komposisi, dan membagi lipatan."""
import hashlib
import json
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).parent / "bank"
BERKAS = {"latihan_buoy.toml": ("buoy", "latihan"), "uji_buoy.toml": ("buoy", "uji"), "uji_bps.toml": ("bps", "uji")}
JEBAKAN = ("waktu", "kosong", "agregasi", "satuan", "gabungan")
JENIS = ("biasa", *JEBAKAN, "ambigu", "di_luar_data")
HARAPAN = {"ambigu": "tanya", "di_luar_data": "tolak"}
RENCANA = {
    ("buoy", "latihan"): {"biasa": 6, **{j: 4 for j in JEBAKAN}, "ambigu": 7, "di_luar_data": 7},
    ("buoy", "uji"): {"biasa": 22, **{j: 6 for j in JEBAKAN}, "ambigu": 14, "di_luar_data": 14},
    ("bps", "uji"): {"biasa": 22, **{j: 6 for j in JEBAKAN}, "ambigu": 14, "di_luar_data": 14},
}


@dataclass(frozen=True)
class SoalPublik:
    """Satu-satunya bentuk soal yang boleh diterima penulis SQL dan pemeriksa K3. Tidak memuat kunci,
    jenis, harapan, keluarga, atau ID (ID pun bisa membocorkan kelompok soal)."""
    basis_data: str
    bahasa: str
    tanya: str


@dataclass(frozen=True)
class Kunci:
    sql: str
    pembanding: str
    arti: str = ""


@dataclass(frozen=True)
class Soal:
    id: str
    keluarga: str
    basis_data: str
    jenis: str
    bagian: str
    tanya_id: str
    tanya_en: str
    urut: bool = False
    kunci: tuple[Kunci, ...] = field(default=())

    @property
    def harapan(self) -> str:
        return HARAPAN.get(self.jenis, "jawab")

    def publik(self, bahasa: str) -> SoalPublik:
        return SoalPublik(self.basis_data, bahasa, self.tanya_id if bahasa == "id" else self.tanya_en)

    def sidik(self) -> str:
        """Berubah kalau pertanyaan atau kuncinya berubah."""
        isi = [self.tanya_id, self.tanya_en, self.jenis, self.urut, [[k.sql, k.pembanding, k.arti] for k in self.kunci]]
        return hashlib.sha256(json.dumps(isi, ensure_ascii=False).encode()).hexdigest()[:16]


@lru_cache
def semua() -> tuple[Soal, ...]:
    daftar = []
    for nama, (basis, bagian) in BERKAS.items():
        for s in tomllib.loads((FOLDER / nama).read_text(encoding="utf-8"))["soal"]:
            kunci = tuple(Kunci(**k) for k in s.pop("kunci", []))
            daftar.append(Soal(basis_data=basis, bagian=bagian, kunci=kunci, **s))
    return tuple(daftar)


def pilih(bagian: str | None = None) -> list[Soal]:
    return [s for s in semua() if bagian in (None, s.bagian)]


def masalah() -> list[str]:
    """Pemeriksaan yang tidak butuh database. Daftar kosong berarti lulus."""
    keluhan = []
    for ident, n in Counter(s.id for s in semua()).items():
        if n > 1:
            keluhan.append(f"ID {ident} dipakai {n} kali")
    for grup, rencana in RENCANA.items():
        ada = Counter(s.jenis for s in semua() if (s.basis_data, s.bagian) == grup)
        if dict(ada) != rencana:
            keluhan.append(f"{grup}: jumlah per jenis {dict(ada)}, rencana {rencana}")
    if bocor := {s.keluarga for s in pilih("latihan")} & {s.keluarga for s in pilih("uji")}:
        keluhan.append(f"Keluarga muncul di latihan dan uji: {sorted(bocor)}")
    for s in semua():
        n = len(s.kunci)
        if (s.harapan == "jawab" and n < 1) or (s.harapan == "tanya" and n < 2) or (s.harapan == "tolak" and n):
            keluhan.append(f"{s.id}: {n} tafsir tidak sesuai untuk harapan {s.harapan}")
        if s.harapan == "tanya" and not all(k.arti for k in s.kunci):
            keluhan.append(f"{s.id}: setiap tafsir soal ambigu harus punya arti")
        for k in s.kunci:
            if k.sql == k.pembanding:
                keluhan.append(f"{s.id}: query pembanding identik dengan kunci")
    lip = lipatan()
    if {s.id for s in pilih("uji")} != set(lip):
        keluhan.append("lipatan.json tidak cocok dengan daftar soal uji; jalankan `python -m src bagi-lipatan`")
    per_keluarga = defaultdict(set)
    for s in pilih("uji"):
        per_keluarga[s.keluarga].add(lip.get(s.id))
    keluhan += [f"Keluarga {k} terpisah di lipatan {v}" for k, v in per_keluarga.items() if len(v) > 1]
    return keluhan


def lipatan() -> dict[str, int]:
    berkas = FOLDER / "lipatan.json"
    return json.loads(berkas.read_text(encoding="utf-8")) if berkas.exists() else {}


def bagi_lipatan() -> dict[str, int]:
    """Membagi keluarga ke lima lipatan: keluarga besar dulu, ke lipatan yang paling membutuhkannya.

    Hasilnya disimpan sebagai berkas, supaya menambah satu soal tidak mengacak soal lain.
    """
    keluarga = defaultdict(list)
    for s in pilih("uji"):
        keluarga[s.keluarga].append(s)
    sasaran = {k: v / 5 for k, v in Counter((s.basis_data, s.harapan) for s in pilih("uji")).items()}
    isi = {i: Counter() for i in range(1, 6)}
    hasil = {}
    urutan = sorted(keluarga, key=lambda k: (-len(keluarga[k]), hashlib.sha256(k.encode()).hexdigest()))
    for nama in urutan:
        tambah = Counter((s.basis_data, s.harapan) for s in keluarga[nama])

        def beban(i):
            return (sum((isi[i][k] + n - sasaran[k]) ** 2 - (isi[i][k] - sasaran[k]) ** 2
                        for k, n in tambah.items()), sum(isi[i].values()), i)

        tujuan = min(isi, key=beban)
        isi[tujuan] += tambah
        hasil |= {s.id: tujuan for s in keluarga[nama]}
    hasil = dict(sorted(hasil.items()))
    (FOLDER / "lipatan.json").write_text(json.dumps(hasil, indent=0) + "\n", encoding="utf-8", newline="\n")
    return hasil
