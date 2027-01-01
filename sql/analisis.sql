-- Syarat selesai Milestone 2: satu query yang menampilkan tingkat kesalahan per model dan jenis soal.
-- salah_tanpa_tanda = query berjalan, hasilnya tidak kosong, tetapi keliru.
SELECT model, versi_prompt, jenis, count(*) AS jumlah_soal,
       count(*) FILTER (WHERE NOT tepat) AS salah,
       round(100.0 * count(*) FILTER (WHERE NOT tepat) / count(*), 1) AS persen_salah,
       count(*) FILTER (WHERE NOT tepat AND status = 'ada_hasil') AS salah_tanpa_tanda
FROM evaluasi.v_jawaban
WHERE bahasa = 'id' AND percobaan = 0 AND bagian = 'uji'
GROUP BY model, versi_prompt, jenis
ORDER BY model, versi_prompt, persen_salah DESC;
