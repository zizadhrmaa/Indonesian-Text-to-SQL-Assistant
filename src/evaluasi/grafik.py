"""Grafik Milestone 1: jenis soal yang paling sering gagal di setiap model."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

from .. import gudang, konfigurasi as k
from ..penulis.klien import MODEL
from ..penulis.uji import id_model
from .ringkasan import peta

LABEL = {"biasa": "Biasa", "waktu": "Waktu", "kosong": "Nilai kosong", "agregasi": "Agregasi", "satuan": "Satuan",
         "gabungan": "Gabungan tabel", "ambigu": "Ambigu", "di_luar_data": "Di luar data"}


def peta_kegagalan(nama_model: list[str], bagian: str, tujuan: str):
    with gudang.hubung() as c:
        data = peta(c, [id_model(MODEL[m]) for m in nama_model], bagian)
    sel = {(d["jenis"], d["model"]): d for d in data}
    jenis = sorted({d["jenis"] for d in data}, key=lambda j: -sum(d["k"] / d["n"] for d in data if d["jenis"] == j))
    skala = LinearSegmentedColormap.from_list("biru", ["#f1f7fe", "#84b9f3", "#257de0", "#0e3d7e"])
    fig, ax = plt.subplots(figsize=(1.9 * len(nama_model) + 2.2, 0.55 * len(jenis) + 1.7), dpi=160)
    nilai = [[sel[j, m]["persen"] for m in nama_model] for j in jenis]
    ax.pcolormesh(nilai, cmap=skala, vmin=0, vmax=100, edgecolors="white", linewidth=2)
    for y, j in enumerate(jenis):
        for x, m in enumerate(nama_model):
            d = sel[j, m]
            ax.text(x + .5, y + .5, f"{d['persen']:.0f}%  ({d['k']}/{d['n']})", ha="center", va="center", fontsize=9,
                    color="white" if d["persen"] >= 62 else "#191919")
    ax.set_xticks([i + .5 for i in range(len(nama_model))], nama_model)
    ax.set_yticks([i + .5 for i in range(len(jenis))], [LABEL[j] for j in jenis])
    ax.invert_yaxis()
    ax.xaxis.tick_top()
    ax.tick_params(length=0, labelsize=10, colors="#191919")
    ax.spines[:].set_visible(False)
    judul = f"Persentase soal {bagian} yang gagal, per jenis dan model"
    if gudang.SKEMA != "evaluasi":
        judul = "SIMULASI, bukan hasil model\n" + judul
    ax.set_title(judul, loc="left", fontsize=11, pad=12, color="#191919")
    berkas = k.FOLDER_KELUARAN / tujuan
    berkas.parent.mkdir(exist_ok=True)
    fig.savefig(berkas, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Grafik: {berkas}")
    return berkas
