# Asisten SQL yang Tahu Kapan Harus Ragu

Asisten ini mengubah pertanyaan berbahasa Indonesia menjadi SQL. SQL yang salah sering tetap berjalan dan menghasilkan angka yang tampak wajar, jadi proyek ini menguji satu hal: **kapan jawaban AI sebaiknya tidak ditampilkan?**

> **Status:** kode, bank soal, dan pengujian otomatis sudah ada. Pengujian dengan model sungguhan belum dijalankan, jadi belum ada temuan. Angka di `web/data/simulasi.json` berasal dari model tiruan.

## Cara kerjanya

1. **Penulis SQL** (Qwen2.5-Coder 7B, Haiku 5.5, atau Sonnet 5.6) membalas dengan SQL, pertanyaan balik, atau penolakan.
2. **Pelaksana** menjalankan SQL dengan akun yang hanya bisa membaca, paling lama 5 detik.
3. **Penilai** memutuskan apakah jawabannya ditampilkan. Ada empat cara yang dibandingkan:

| Kode | Cara |
|---|---|
| K0 | Tampilkan semua hasil |
| K1 | Tahan hasil kosong |
| K2 | Tanyakan lima kali, tampilkan kalau cukup sering sama |
| K3 | Minta model lain memeriksa |

Pengujiannya memakai 200 soal: 40 soal latihan dan 160 soal uji, tentang data buoy laut NOAA dan indikator BPS. Ambang K2 dan K3 dipilih dengan validasi silang lima lipatan, dan pertanyaan yang mirip selalu berada di lipatan yang sama.

## Menjalankan

Butuh Python 3.13, dan PostgreSQL 13 atau lebih baru yang terpasang (cukup programnya) atau Docker.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m src siapkan-env         # membuat .env dengan kata sandi acak
python -m src klaster-mulai       # atau: docker compose up -d
```

Siapkan modelnya:

```bash
ollama pull qwen2.5-coder:7b
ant auth login                    # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

**Milestone 1, satu perintah.** Memuat data buoy, memeriksa kunci, membuktikan `DELETE` ditolak, menguji tiga model, lalu menggambar grafiknya:

```bash
python -m src m1
```

Tambahkan `--model haiku,sonnet` kalau Ollama belum terpasang.

**Pengujian penuh.** Isi dulu `FOLDER_BPS` di `.env` ([cara mendapatkan datanya](data/README.md)).

```bash
python -m src siapkan-db
python -m src periksa-kunci
python -m src periksa-manual                       # manusia mengesahkan setiap soal
python -m src bekukan-prompt                       # setelah ini prompt tidak boleh berubah
python -m src uji --bagian uji --model qwen
python -m src uji --bagian uji --model haiku,sonnet --batch   # setengah harga, jalankan lagi untuk mengambil hasil
python -m src periksa-k3
python -m src putuskan
python -m src analisis
python -m src ekspor                               # menulis web/data/hasil.json
```

Semua pengujian bisa dihentikan dan dilanjutkan. Jawaban yang sudah tersimpan tidak diminta lagi. `python -m src status` menampilkan biaya sejauh ini, dan program berhenti sebelum melewati `BATAS_BIAYA_USD`.

**Mencoba tanpa model dan tanpa biaya:**

```bash
python -m src simulasi
python -m http.server -d web 8000                  # buka http://localhost:8000/?simulasi
pytest
```

## Isi repositori

| Folder | Isi |
|---|---|
| `src/soal` | Bank soal, kunci, pemeriksaan kunci, pembagian lipatan |
| `src/penulis` | Prompt dan panggilan ke model |
| `src/pelaksana` | Pemeriksaan SQL dan eksekusi hanya-baca |
| `src/penilai` | K0 sampai K3 dan pemilihan ambang |
| `src/evaluasi` | Aturan pembandingan, statistik, grafik |
| `sql` | Skema dan izin database |
| `web` | Dasbor statis yang hanya membaca satu berkas JSON |
| `docs` | [Keputusan teknis](docs/keputusan.md), [dugaan awal](docs/dugaan.md) |

## Batasan

- Setiap jenis jebakan hanya punya 12 soal uji, jadi hasil per jenis adalah petunjuk.
- Soal diusulkan AI dan diperiksa satu orang.
- Haiku dan Sonnet berasal dari penyedia yang sama, jadi bisa punya kelemahan serupa saat saling memeriksa.
- Haiku dan Sonnet tidak menerima pengaturan `temperature`, sedangkan ulangan Qwen memakai 0,7.
