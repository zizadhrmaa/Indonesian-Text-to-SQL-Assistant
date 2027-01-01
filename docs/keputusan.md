# Keputusan teknis

Hal-hal yang tidak diatur spesifikasi, atau yang sengaja dibuat lebih ketat.

## Menilai jawaban

- **Bilangan bulat harus persis sama.** Toleransi 0,2% hanya berlaku untuk pecahan. Tanpa ini, tahun 2024 dianggap sama dengan 2025.
- **Pemetaan kolom harus konsisten.** Kalau kunci punya dua kolom, setiap kolom dipasangkan dengan satu kolom hasil untuk semua baris. Nilai yang kebetulan muncul di kolom lain tidak dihitung.
- **Satu baris berisi NULL semua dianggap hasil kosong.** `avg()` tanpa data menghasilkan bentuk ini.
- **Gangguan layanan bukan kesalahan model.** Koneksi putus atau server sibuk menghentikan program dan tidak disimpan. SQL yang gagal, balasan rusak, dan balasan terpotong disimpan sebagai `error`.
- **Zona waktu bawaan UTC** kalau pertanyaan tidak menyebutkannya. Aturan ini ada di prompt, jadi model mengetahuinya.

## Memilih ambang

- **Ambang dipilih ulang untuk setiap hukuman c**, karena ambang terbaik bergantung pada mahalnya kesalahan. Itu sebabnya keputusan disimpan per hukuman.
- **"Tidak pernah tampil" termasuk pilihan ambang.** Kalau hukuman besar dan skor tidak informatif, itu memang pilihan terbaik.
- **Kalau seri, ambang yang lebih tinggi menang.**
- **K2 tidak memakai informasi dari bank soal**, seperti apakah urutan penting, karena sistem nyata tidak mengetahuinya.

## Membandingkan model

- **Instruksi sistem tetap berbahasa Indonesia untuk kedua bahasa.** Jadi E3 hanya mengukur pengaruh bahasa pertanyaan.
- **Tidak ada model cadangan otomatis.** Penolakan dari Claude dicatat sebagai error. Kalau dialihkan ke model lain, nilainya bukan lagi milik model yang diuji.
- **Versi prompt dihitung dari isinya**, termasuk pengaturan model. Perubahan sekecil apa pun membuat versi baru, dan soal uji hanya bisa dijalankan setelah prompt dibekukan.

## Keamanan

- **Ada dua lapis.** `sqlglot` menolak selain satu `SELECT` pada tabel yang diizinkan. Kalau lapis ini tertipu, akun database tetap tidak punya izin menulis atau membaca kunci.
- **Model tidak pernah menerima ID, jenis, atau kunci soal.** Kelas `SoalPublik` hanya punya tiga isian: basis data, bahasa, dan pertanyaan.
- **Paling banyak tiga query berjalan bersamaan**, supaya batas 5 detik tidak terlewati hanya karena komputer sibuk.

## Tambahan pada `skema_evaluasi.sql`

| Tambahan | Alasan |
|---|---|
| `riwayat_kunci` | Kunci hanya boleh berubah setelah pengujian kalau alasannya dicatat |
| `fakta_pemeriksaan` | Skor dan alasan K3 disimpan supaya tidak dibayar dua kali |
| `antrian_batch` | Batch yang sudah dikirim tidak terkirim ulang kalau program terhenti |
| `hukuman`, `ambang`, `skenario` di `fakta_keputusan` | Keputusan bergantung pada ketiganya; E5 memakai skenario `buoy_ke_bps` |
| `versi_model`, `pengaturan`, `biaya_usd`, `pesan_error` | Dibutuhkan untuk laporan dan penelusuran kesalahan |
| Schema `evaluasi_simulasi` | Hasil model tiruan tidak tercampur dengan hasil asli |

## Temuan saat menyusun soal

- Persentase penduduk miskin September 2023 kosong untuk semua wilayah, jadi "kemiskinan 2023" hanya punya satu arti.
- Arah angin stasiun 46006: rata-rata biasa 188,5°, rata-rata melingkar sekitar 356°.
