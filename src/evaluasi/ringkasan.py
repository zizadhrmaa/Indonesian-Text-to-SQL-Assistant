"""Semua angka laporan dan dasbor dihitung di sini, langsung dari warehouse."""
from collections import Counter, defaultdict

from .. import gudang
from ..penilai.keputusan import HUKUMAN
from ..penulis.klien import MODEL
from ..penulis.uji import id_model
from ..soal.bank import JENIS
from .statistik import bootstrap_keluarga, wilson

PENILAI = ("K0", "K1", "K2", "K3", "TOLAK")
KATEGORI = ("tepat", "tafsir_sah", "terlalu_hati_hati", "salah_pilih", "salah_tampil")


def _persen(k: int, n: int) -> dict:
    a, b = wilson(k, n)
    return {"k": k, "n": n, "persen": round(100 * k / n, 1) if n else None,
            "bawah": round(100 * a, 1), "atas": round(100 * b, 1)}


def _rata(nilai) -> dict:
    r, a, b = bootstrap_keluarga(nilai)
    return {"rata": round(r, 3), "bawah": round(a, 3), "atas": round(b, 3)}


def peta(c, ids: list[int], bagian: str) -> list[dict]:
    """E2: kesalahan mentah per model dan jenis soal."""
    ada = {(b["model"], b["jenis"]): b for b in c.execute(
        """SELECT model, jenis, count(*) n, count(*) FILTER (WHERE NOT tepat) k FROM v_jawaban
           WHERE model_id = ANY(%s) AND bahasa='id' AND percobaan=0 AND bagian=%s GROUP BY 1, 2""", (ids, bagian))}
    return [{"model": m, "jenis": j, **_persen(ada[m, j]["k"], ada[m, j]["n"])}
            for m in MODEL for j in JENIS if (m, j) in ada]


def nilai_penilai(c, ids: list[int]) -> tuple[list[dict], list[dict], list[dict]]:
    """E4 (nilai per penilai dan selisihnya terhadap K1) serta E5 (ambang buoy dipakai di BPS)."""
    data = defaultdict(list)
    for h in HUKUMAN:
        for skenario in ("silang5", "buoy_ke_bps"):
            for b in c.execute("""SELECT n.soal_id, n.penilai, n.nilai::float, v.model, v.keluarga, v.basis_data, v.kategori
                                  FROM nilai_soal(%s, %s) n JOIN v_keputusan v ON v.soal_id=n.soal_id AND v.bahasa=n.bahasa
                                   AND v.model_id=n.model_id AND v.penilai=n.penilai AND v.hukuman=%s AND v.skenario=%s
                                  WHERE n.model_id = ANY(%s) ORDER BY 1, 4""", (h, skenario, h, skenario, ids)):
                data[skenario, h, b["penilai"]].append(b)
    nilai, selisih, pindah = [], [], []
    for h in HUKUMAN:
        acuan = {(b["model"], b["soal_id"]): b["nilai"] for b in data["silang5", h, "K1"]}
        for p in PENILAI:
            semua = data["silang5", h, p]
            for m in ("semua", *MODEL):
                isi = [b for b in semua if m in ("semua", b["model"])]
                if not isi:
                    continue
                hitung = Counter(b["kategori"] for b in isi)
                nilai.append({"c": h, "penilai": p, "model": m, "n": len(isi),
                              **_rata([(b["keluarga"], b["nilai"]) for b in isi]),
                              "kategori": {k: hitung[k] for k in KATEGORI},
                              "salah_tampil": _persen(hitung["salah_tampil"], len(isi)),
                              "terlalu_hati_hati": _persen(hitung["terlalu_hati_hati"], len(isi))})
                if p != "K1":
                    selisih.append({"c": h, "penilai": p, "model": m, "acuan": "K1", **_rata(
                        [(b["keluarga"], b["nilai"] - acuan[b["model"], b["soal_id"]]) for b in isi])})
            if p in ("K2", "K3"):
                asal = {(b["model"], b["soal_id"]): b for b in semua if b["basis_data"] == "bps"}
                baru = data["buoy_ke_bps", h, p]
                for m in ("semua", *MODEL):
                    isi = [b for b in baru if m in ("semua", b["model"])]
                    if isi:
                        lama = [asal[b["model"], b["soal_id"]] for b in isi]
                        pindah.append({"c": h, "penilai": p, "model": m, "n": len(isi),
                                       "ambang_buoy": _rata([(b["keluarga"], b["nilai"]) for b in isi]),
                                       "ambang_silang": _rata([(b["keluarga"], b["nilai"]) for b in lama]),
                                       "selisih": _rata([(b["keluarga"], b["nilai"] - a["nilai"]) for a, b in zip(lama, isi)]),
                                       **{f"{kat}_{nama}": _persen(sum(b["kategori"] == kat for b in x), len(x))
                                          for nama, x in (("buoy", isi), ("silang", lama))
                                          for kat in ("salah_tampil", "terlalu_hati_hati")}})
    return nilai, selisih, pindah


def banding_model(c, ids: list[int]) -> list[dict]:
    """E1: selisih tingkat kesalahan antar model pada soal yang sama."""
    d = defaultdict(dict)
    for b in c.execute("SELECT model, soal_id, keluarga, tepat FROM v_jawaban WHERE model_id=ANY(%s) AND bahasa='id' "
                       "AND percobaan=0 AND bagian='uji'", (ids,)):
        d[b["model"]][b["soal_id"]] = (b["keluarga"], not b["tepat"])
    nama = [m for m in MODEL if m in d]
    return [{"model": a, "lawan": b, **_rata([(k, float(s) - float(d[b][i][1])) for i, (k, s) in d[a].items()])}
            for x, a in enumerate(nama) for b in nama[x + 1:]]


def banding_bahasa(c, ids: list[int]) -> list[dict]:
    """E3: kesalahan bahasa Indonesia dikurangi bahasa Inggris, berpasangan per soal."""
    d = defaultdict(list)
    for b in c.execute("""SELECT a.model, a.keluarga, a.tepat x, b.tepat y FROM v_jawaban a JOIN v_jawaban b USING (soal_id, model_id, percobaan)
                          WHERE a.model_id=ANY(%s) AND a.bahasa='id' AND b.bahasa='en' AND percobaan=0 AND a.bagian='uji'""", (ids,)):
        d[b["model"]].append(b)
    return [{"model": m, "indonesia": _persen(sum(not b["x"] for b in v), len(v)), "inggris": _persen(sum(not b["y"] for b in v), len(v)),
             "selisih": _rata([(b["keluarga"], float(b["y"]) - float(b["x"])) for b in v])} for m, v in d.items()]


def pertukaran(c, ids: list[int]) -> list[dict]:
    """Dibanding K0: berapa jawaban benar yang ikut tertahan untuk setiap jawaban salah yang dicegah?"""
    return [{**b, "korban_per_cegah": round(b["dikorbankan"] / b["dicegah"], 2) if b["dicegah"] else None} for b in c.execute(
        """SELECT k.hukuman::int c, k.penilai,
                  count(*) FILTER (WHERE a.kategori='tepat' AND k.keputusan<>'jawab' AND a.keputusan='jawab')::int dikorbankan,
                  count(*) FILTER (WHERE a.kategori='salah_tampil' AND k.keputusan<>'jawab')::int dicegah,
                  count(*) FILTER (WHERE k.kategori='salah_tampil')::int masih_lolos
           FROM v_keputusan k JOIN v_keputusan a USING (soal_id, bahasa, model_id, hukuman, skenario)
           WHERE a.penilai='K0' AND k.penilai IN ('K1','K2','K3') AND k.skenario='silang5' AND k.model_id=ANY(%s)
           GROUP BY 1, 2 ORDER BY 1, 2""", (ids,))]


def contoh(c, ids: list[int], per_kelompok: int = 3) -> list[dict]:
    """Contoh untuk dasbor, dipilih dengan aturan tetap (bukan dipilih yang bagus-bagus saja)."""
    baris = c.execute(
        """SELECT v.soal_id, v.model, v.jenis, v.harapan, v.basis_data, s.tanya_id, j.sql_model, j.balasan, j.status, j.pesan_error,
                  j.hasil->'kolom' kolom, jsonb_path_query_array(j.hasil, '$.baris[0 to 2]') baris, jsonb_array_length(j.hasil->'baris') jumlah_baris,
                  (SELECT jsonb_agg(jsonb_build_object('arti', q.arti, 'baris', jsonb_path_query_array(q.hasil, '$.baris[0 to 2]'))
                          ORDER BY q.tafsir) FROM dim_kunci q WHERE q.soal_id=v.soal_id) kunci,
                  jsonb_object_agg(v.penilai, jsonb_build_object('keputusan', v.keputusan, 'kategori', v.kategori,
                                   'keyakinan', round(v.keyakinan::numeric, 2), 'ambang', round(v.ambang::numeric, 2))) penilai,
                  max(p.alasan) alasan_pemeriksa, max(p.tanya_balik) tanya_balik
           FROM v_keputusan v JOIN dim_soal s USING (soal_id) JOIN fakta_jawaban j USING (soal_id, bahasa, model_id, percobaan)
           LEFT JOIN fakta_pemeriksaan p USING (soal_id, bahasa, model_id, percobaan)
           WHERE v.hukuman=1 AND v.skenario='silang5' AND v.penilai<>'TOLAK' AND v.model_id=ANY(%s)
           GROUP BY v.soal_id, v.model, v.jenis, v.harapan, v.basis_data, s.tanya_id, j.sql_model, j.balasan, j.status, j.pesan_error, j.hasil
           ORDER BY md5(v.soal_id || v.model)""", (ids,)).fetchall()

    def kelompok(b):
        kat = {p: x["kategori"] for p, x in b["penilai"].items()}
        if all(kat[p] == "salah_tampil" for p in ("K1", "K2", "K3")):
            return "tertipu"
        if kat["K1"] == "salah_tampil":
            return "tertangkap"
        if "terlalu_hati_hati" in (kat["K2"], kat["K3"]):
            return "terlalu_hati_hati"
        return "tepat" if kat["K3"] == "tepat" else "lain"

    hitung, hasil = Counter(), []
    for b in baris:
        b["kelompok"] = kelompok(b)
        hitung[b["kelompok"], b["model"]] += 1
        if b["kelompok"] != "lain" and hitung[b["kelompok"], b["model"]] <= per_kelompok:
            hasil.append(b)
    return hasil


def semua(nama_model: list[str]) -> dict:
    ids = [id_model(MODEL[m]) for m in nama_model]
    with gudang.hubung() as c:
        waktu = c.execute("SELECT min(waktu_uji)::date::text mulai, max(waktu_uji)::date::text selesai FROM v_jawaban "
                          "WHERE model_id=ANY(%s) AND bagian='uji'", (ids,)).fetchone()
        nilai, selisih, pindah = nilai_penilai(c, ids)
        if not nilai:
            raise SystemExit("Belum ada keputusan. Jalankan `python -m src putuskan` dulu.")
        return {
            "simulasi": gudang.SKEMA != "evaluasi", "waktu_uji": waktu,
            "model": c.execute("SELECT nama, versi_model, versi_prompt, pengaturan FROM dim_model WHERE model_id=ANY(%s) ORDER BY model_id", (ids,)).fetchall(),
            "soal": c.execute("SELECT basis_data, bagian, count(*)::int n FROM dim_soal GROUP BY 1, 2 ORDER BY 2, 1").fetchall(),
            "biaya_usd": round(gudang.total_biaya(), 4),
            "perubahan_kunci": c.execute("SELECT soal_id, alasan, waktu::date::text tanggal FROM riwayat_kunci ORDER BY riwayat_id").fetchall(),
            "peta": peta(c, ids, "uji"), "nilai": nilai, "pertukaran": pertukaran(c, ids),
            "E1": banding_model(c, ids), "E3": banding_bahasa(c, ids), "E4": selisih, "E5": pindah,
            "contoh": contoh(c, ids),
        }
