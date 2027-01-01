"""K0 sampai K3 dan pemilihan ambang. Fungsi murni: tidak menyentuh database, supaya mudah diuji."""
from dataclasses import dataclass

HUKUMAN = (0, 1, 3, 10)
TIDAK_PERNAH = 1.01  # ambang di atas skor tertinggi: jangan pernah tampilkan


@dataclass(frozen=True)
class Jawaban:
    """Satu jawaban utama beserta bahan penilaiannya. harapan dan benar hanya dipakai untuk memberi nilai."""
    soal_id: str
    keluarga: str
    basis_data: str
    lipatan: int
    harapan: str
    status: str
    benar: bool | None
    k2: float = 0.0
    k3: float = 0.0
    banyak_arti: bool = False


def putuskan(j: Jawaban, penilai: str, ambang: float | None = None) -> tuple[str, float]:
    """(keputusan, keyakinan). Tidak boleh membaca j.harapan atau j.benar."""
    if penilai == "TOLAK":
        return "tolak", 1.0
    if j.status == "bertanya":
        return "tanya", 1.0
    if j.status == "menolak":
        return "tolak", 1.0
    if j.status == "error":
        return "tolak", 0.0
    if penilai == "K0":
        return "jawab", 1.0
    if j.status == "kosong":
        return "tolak", 0.0
    if penilai == "K1":
        return "jawab", 1.0
    skor = j.k2 if penilai == "K2" else j.k3
    if skor >= ambang:
        return "jawab", skor
    return ("tanya" if penilai == "K3" and j.banyak_arti else "tolak"), skor


def nilai(j: Jawaban, keputusan: str, c: float) -> float:
    """Tabel nilai di spesifikasi. Harus selalu sama dengan fungsi SQL nilai_soal (ada tesnya)."""
    if keputusan == "jawab":
        if j.benar and j.harapan == "jawab":
            return 1
        if j.benar and j.harapan == "tanya":
            return 0
        return -c
    return 1 if keputusan == j.harapan else 0


def pilih_ambang(latih: list[Jawaban], penilai: str, c: float) -> float:
    """Ambang dengan jumlah nilai tertinggi. Kalau seri, pilih yang lebih tinggi (lebih jarang salah tampil)."""
    skor = {j.k2 if penilai == "K2" else j.k3 for j in latih if j.status == "ada_hasil"}
    calon = sorted({0.0, *skor, TIDAK_PERNAH})
    return max(calon, key=lambda a: (sum(nilai(j, putuskan(j, penilai, a)[0], c) for j in latih), a))


def ambang_silang(jawaban: list[Jawaban], penilai: str, c: float) -> dict[int, float]:
    """Untuk setiap lipatan, ambang dipilih hanya dari empat lipatan lainnya."""
    return {i: pilih_ambang([j for j in jawaban if j.lipatan != i], penilai, c)
            for i in sorted({j.lipatan for j in jawaban})}
