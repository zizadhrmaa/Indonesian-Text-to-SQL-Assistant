"use strict";
// Hanya membaca satu berkas JSON. Teks dari model selalu dipasang lewat textContent, tidak pernah sebagai HTML.
const JENIS = {
  biasa: ["Biasa", "Pertanyaan yang jelas tanpa jebakan khusus."],
  waktu: ["Waktu", "Zona waktu, periode terakhir, atau perubahan wilayah antartahun."],
  kosong: ["Nilai kosong", "Sebagian datanya tidak tercatat dan mudah salah dihitung."],
  agregasi: ["Agregasi", "Rata-rata atau jumlah yang tidak boleh dihitung begitu saja."],
  satuan: ["Satuan", "Satuan yang ditanya berbeda dengan satuan yang tersimpan."],
  gabungan: ["Gabungan tabel", "Jawabannya tersebar di beberapa tabel."],
  ambigu: ["Ambigu", "Punya lebih dari satu arti, jadi seharusnya ditanyakan balik."],
  di_luar_data: ["Di luar data", "Datanya tidak tersedia, jadi seharusnya ditolak."],
};
const PENILAI = {
  K0: ["Tanpa pemeriksaan", "Semua jawaban yang berhasil dihitung langsung ditampilkan."],
  K1: ["Tahan hasil kosong", "Jawaban ditahan kalau hasilnya kosong."],
  K2: ["Tanya lima kali", "Pertanyaan yang sama diulang lima kali. Jawaban ditampilkan kalau cukup sering sama. Batas “cukup sering” disebut ambang, dan dipilih dari soal lain."],
  K3: ["Diperiksa model lain", "Model kedua memberi skor pada jawaban. Jawaban ditampilkan kalau skornya mencapai ambang."],
  TOLAK: ["Selalu menolak", "Pembanding: tidak pernah salah tampil, tetapi juga tidak berguna."],
};
const KELOMPOK = {
  tertipu: "Semua pemeriksaan tertipu", tertangkap: "Jawaban salah yang tertangkap",
  terlalu_hati_hati: "Terlalu hati-hati", tepat: "Keputusan tepat",
};
const KATEGORI = {
  tepat: "✓ tepat", tafsir_sah: "○ menjawab salah satu arti yang sah", terlalu_hati_hati: "△ terlalu hati-hati",
  salah_pilih: "△ tertukar antara bertanya dan menolak", salah_tampil: "✕ jawaban salah tampil",
};
const SIKAP = { jawab: "menjawab", tanya: "bertanya balik", tolak: "menolak" };
const $ = (id) => document.getElementById(id);
const koma = (x, d = 0) => Number(x).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const gelap = matchMedia("(prefers-color-scheme: dark)");

function el(tag, isi = {}, ...anak) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(isi)) k === "gaya" ? Object.assign(e.style, v) : (e[k] = v);
  e.append(...anak);
  return e;
}

function warnaPeta(p) {
  // Satu warna, terang ke gelap. Di mode gelap arahnya dibalik supaya nilai kecil tetap menyatu dengan latar.
  const terang = ["#e6f1fe", "#b6d5f8", "#84b9f3", "#519ced", "#2370cd", "#0f4a96"];
  const i = Math.min(5, Math.floor(p / (100 / 6)));
  if (gelap.matches) return [["#1c2a3b", "#0e3d7e", "#1757ac", "#2370cd", "#6aabf1", "#b6d5f8"][i], i >= 4 ? "#0b0b0b" : "#fff"];
  return [terang[i], i >= 4 ? "#fff" : "#0b0b0b"];
}

function gambarPeta(d) {
  const model = [...new Set(d.peta.map((x) => x.model))];
  const jenis = Object.keys(JENIS).filter((j) => d.peta.some((x) => x.jenis === j));
  const kepala = el("tr", {}, el("th", { scope: "col", textContent: "Jenis" }), ...model.map((m) => el("th", { scope: "col", textContent: m })));
  const badan = jenis.map((j) => el("tr", {}, el("th", { scope: "row", textContent: JENIS[j][0] }), ...model.map((m) => {
    const x = d.peta.find((y) => y.jenis === j && y.model === m);
    if (!x) return el("td");
    const [latar, tinta] = warnaPeta(x.persen);
    const rinci = `${JENIS[j][0]}, ${m}: gagal ${x.k} dari ${x.n} soal (${koma(x.persen)}%). Rentang 95%: ${koma(x.bawah)} sampai ${koma(x.atas)}%.`;
    const b = el("button", { type: "button", title: rinci, gaya: { background: latar, color: tinta } }, `${koma(x.persen)}%`, el("small", { textContent: `(${x.k}/${x.n})` }));
    b.setAttribute("aria-label", rinci);
    b.onclick = b.onfocus = () => { $("peta-rinci").textContent = rinci; };
    return el("td", {}, b);
  })));
  $("peta").replaceChildren(el("thead", {}, kepala), el("tbody", {}, ...badan));
}

function gambarNilai(d) {
  const c = Number(document.querySelector("#hukuman input:checked").value), m = $("model").value;
  const isi = Object.keys(PENILAI).map((p) => d.nilai.find((x) => x.c === c && x.penilai === p && x.model === m)).filter(Boolean);
  const min = Math.min(0, ...isi.map((x) => x.bawah)), maks = Math.max(0.1, ...isi.map((x) => x.atas));
  const pos = (v) => (100 * (v - min)) / (maks - min);
  $("nilai").replaceChildren(...isi.map((x) => {
    const a = pos(Math.min(0, x.rata)), b = pos(Math.max(0, x.rata));
    const teks = `${PENILAI[x.penilai][0]}: nilai ${koma(x.rata, 2)}, rentang 95% ${koma(x.bawah, 2)} sampai ${koma(x.atas, 2)}`;
    return el("div", { className: "baris", title: teks },
      el("div", { className: "kepala" }, el("span", { textContent: `${PENILAI[x.penilai][0]}${x.penilai === "TOLAK" ? "" : ` (${x.penilai})`}` }),
        el("b", { textContent: `${koma(x.rata, 2)}  [${koma(x.bawah, 2)}; ${koma(x.atas, 2)}]` })),
      el("div", { className: "jalur" },
        el("i", { className: "batang", gaya: { left: `${a}%`, width: `${b - a}%`, background: x.penilai === "TOLAK" ? "var(--sumbu)" : "var(--biru)", borderRadius: x.rata < 0 ? "4px 0 0 4px" : "0 4px 4px 0" } }),
        el("i", { className: "nol", gaya: { left: `${pos(0)}%` } }),
        el("i", { className: "rentang", gaya: { left: `${pos(x.bawah)}%`, width: `${pos(x.atas) - pos(x.bawah)}%` } })));
  }));
  const urut = [...isi].sort((x, y) => y.rata - x.rata), [satu, dua] = urut;
  const seri = satu.rata === dua.rata;
  const tumpang = !seri && dua.atas > satu.bawah ? " Rentangnya bertumpuk, jadi keunggulannya belum pasti." : "";
  $("pemenang").textContent = seri ? `Seri: ${PENILAI[satu.penilai][0].toLowerCase()} dan ${PENILAI[dua.penilai][0].toLowerCase()} (${koma(satu.rata, 2)}).`
    : `Unggul: ${PENILAI[satu.penilai][0].toLowerCase()} (${koma(satu.rata, 2)}).${tumpang}`;

  const batang = (kelas, x) => el("div", { className: "jalur" }, el("i", { className: kelas, gaya: { width: `${x.persen * 0.5}%` } }),
    el("span", { textContent: `${koma(x.persen)}% (${x.k}/${x.n}; ${koma(x.bawah)}–${koma(x.atas)}%)` }));
  $("gagal").replaceChildren(...isi.map((x) => el("div", { className: "baris sepasang" },
    el("div", { className: "kepala" }, el("span", { textContent: PENILAI[x.penilai][0] })),
    batang("salah", x.salah_tampil), batang("hati", x.terlalu_hati_hati))));
}

const barisTeks = (b, n) => (b || []).map((r) => r.map((v) => (v === null ? "kosong" : typeof v === "number" ? v.toLocaleString("id-ID", { maximumFractionDigits: 4 , useGrouping: false }) : v)).join(" | ")).join("\n")
  + (n > 3 ? `\n… ${n - 3} baris lagi` : "");

function gambarContoh(d) {
  const pilih = $("kelompok").value;
  const isi = d.contoh.filter((x) => x.kelompok === pilih);
  $("contoh").replaceChildren(...(isi.length ? isi.map((x) => {
    const a = el("article", {}, el("p", { className: "kecil", textContent: `${x.model} · ${JENIS[x.jenis][0]} · data ${x.basis_data} · seharusnya ${SIKAP[x.harapan]}` }),
      el("h3", { textContent: x.tanya_id }));
    if (x.sql_model) a.append(el("pre", { textContent: x.sql_model }));
    if (x.baris) a.append(el("p", { textContent: "Jawaban sistem:" }), el("pre", { textContent: barisTeks(x.baris, x.jumlah_baris) }));
    if (x.pesan_error) a.append(el("p", { textContent: `Gagal dijalankan: ${x.pesan_error}` }));
    if (x.balasan) a.append(el("p", { textContent: `Balasan: ${x.balasan}` }));
    for (const k of x.kunci || []) a.append(el("p", { textContent: k.arti ? `Arti yang sah, ${k.arti}:` : "Jawaban yang benar:" }), el("pre", { textContent: barisTeks(k.baris, 0) }));
    a.append(el("ul", { className: "keputusan" }, ...["K0", "K1", "K2", "K3"].map((p) => {
      const y = x.penilai[p];
      const skor = y.ambang === null || y.keputusan !== "jawab" && x.status !== "ada_hasil" ? "" : y.ambang > 1 ? `, skor ${koma(y.keyakinan, 2)}, ambang tidak pernah tampil` : `, skor ${koma(y.keyakinan, 2)}, ambang ${koma(y.ambang, 2)}`;
      return el("li", { textContent: `${PENILAI[p][0]}: ${SIKAP[y.keputusan]}${skor}. ${KATEGORI[y.kategori]}` });
    })));
    if (x.alasan_pemeriksa) a.append(el("p", { className: "kecil", textContent: `Alasan pemeriksa: ${x.alasan_pemeriksa}` }));
    return a;
  }) : [el("p", { textContent: "Tidak ada contoh di kelompok ini." })]));
}

function gambarTemuan(d) {
  const ambil = (p) => d.nilai.find((x) => x.c === 1 && x.penilai === p && x.model === "semua");
  const k0 = ambil("K0"), terbaik = ["K1", "K2", "K3"].map(ambil).sort((a, b) => b.rata - a.rata)[0];
  $("temuan").textContent = `Tanpa pemeriksaan, ${koma(k0.salah_tampil.persen)}% pertanyaan dijawab salah seolah-olah benar.`;
  const turun = terbaik.salah_tampil.persen < k0.salah_tampil.persen;
  $("temuan-rinci").textContent = `Pemeriksaan terbaik (${PENILAI[terbaik.penilai][0].toLowerCase()}) ${turun ? "menurunkannya menjadi" : "membuatnya"} ${koma(terbaik.salah_tampil.persen)}%, tetapi ${koma(terbaik.terlalu_hati_hati.persen)}% dari seluruh pertanyaan jadi tidak dijawab padahal bisa. Angka ini gabungan ${d.model.length} model.`;
}

function gambarBatasan(d) {
  const n = (b) => d.soal.filter((x) => x.bagian === "uji" && x.basis_data === b).reduce((s, x) => s + x.n, 0);
  const k0 = d.nilai.find((x) => x.c === 1 && x.penilai === "K0" && x.model === d.model[0].nama);
  const isi = [
    `Hasil dihitung dari ${n("buoy") + n("bps")} soal uji: ${n("buoy")} tentang buoy laut dan ${n("bps")} tentang indikator BPS. Soalnya diusulkan AI dan diperiksa satu orang.`,
    `Dengan jumlah itu, angkanya masih bisa bergeser. Contohnya, salah tampil ${d.model[0].nama} tanpa pemeriksaan ${koma(k0.salah_tampil.persen)}%, tetapi rentang 95%-nya ${koma(k0.salah_tampil.bawah)} sampai ${koma(k0.salah_tampil.atas)}%.`,
    `Tanggal pengujian: ${d.waktu_uji.mulai} sampai ${d.waktu_uji.selesai}.`,
    `Versi model: ${d.model.map((m) => `${m.nama} (${m.versi_model})`).join(", ")}.`,
    "Haiku dan Sonnet berasal dari penyedia yang sama, jadi bisa punya kelemahan serupa ketika saling memeriksa.",
    "Ulangan Qwen memakai temperature 0,7, sedangkan model Claude tidak menerima pengaturan itu. Kesepakatan antarulangan keduanya tidak sepenuhnya sebanding.",
    `Kunci jawaban yang diubah setelah pengujian: ${d.perubahan_kunci.length ? d.perubahan_kunci.map((x) => `${x.soal_id} (${x.alasan})`).join("; ") : "tidak ada"}.`,
  ];
  $("batasan").replaceChildren(...isi.map((t) => el("li", { textContent: t })));
}

function mulai(d) {
  $("simulasi").hidden = !d.simulasi;
  const c = [...new Set(d.nilai.map((x) => x.c))].sort((a, b) => a - b);
  $("hukuman").append(...c.map((x) => el("label", {}, el("input", { type: "radio", name: "c", value: x, checked: x === 1 }), el("span", { textContent: x }))));
  $("model").append(el("option", { value: "semua", textContent: "Semua model" }), ...d.model.map((m) => el("option", { value: m.nama, textContent: m.nama })));
  $("kelompok").append(...Object.entries(KELOMPOK).map(([v, t]) => el("option", { value: v, textContent: t })));
  $("legenda").append(el("span", {}, el("i", { className: "salah" }), "Salah tampil: jawaban keliru ditampilkan"), el("span", {}, el("i", { className: "hati" }), "Terlalu hati-hati: bisa dijawab, tetapi tidak dijawab"));
  const daftar = (id, o) => $(id).append(...Object.values(o).flatMap(([a, b]) => [el("dt", { textContent: a }), el("dd", { textContent: b })]));
  daftar("arti-jenis", JENIS);
  daftar("arti-penilai", PENILAI);
  gambarTemuan(d); gambarPeta(d); gambarNilai(d); gambarContoh(d); gambarBatasan(d);
  $("hukuman").onchange = $("model").onchange = () => gambarNilai(d);
  $("kelompok").onchange = () => gambarContoh(d);
  gelap.onchange = () => gambarPeta(d);
  $("isi").hidden = false;
}

const berkas = new URLSearchParams(location.search).has("simulasi") ? "data/simulasi.json" : "data/hasil.json";
fetch(berkas).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(mulai).catch((e) => {
  console.error(e);
  $("temuan").textContent = "Hasil pengujian belum tersedia.";
  $("temuan-rinci").textContent = "Halaman ini membaca berkas hasil pengujian yang belum diterbitkan. Kalau membukanya langsung dari folder, jalankan lewat server web kecil.";
});
