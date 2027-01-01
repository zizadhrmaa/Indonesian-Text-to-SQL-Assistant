# Data

Data mentah tidak disimpan di repositori ini.

## Buoy laut (NOAA NDBC)

Diunduh otomatis oleh `python -m src m1` atau `siapkan-db` dari ekspor database proyek
[Ocean-Buoy-Data-Pipeline](https://github.com/zizadhrmaa/Ocean-Buoy-Data-Pipeline). Commit-nya dikunci dan setiap berkas dicocokkan dengan sidik SHA-256, jadi datanya selalu sama. Isinya 573.475 pengamatan dari 90 stasiun. Sumber aslinya [National Data Buoy Center](https://www.ndbc.noaa.gov/).

## Indikator BPS

Berkas Excel dari [bps.go.id](https://www.bps.go.id/), disusun untuk lomba Data Slayer 2026. Berkasnya perlu dimiliki sendiri. Isi `FOLDER_BPS` di `.env` dengan folder `1_Data_Mentah_BPS`, lalu jalankan `python -m src siapkan-db`. Pemuatannya memeriksa jumlah baris dan berhenti kalau tidak sesuai (2.595 baris).
