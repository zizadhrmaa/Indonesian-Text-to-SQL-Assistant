"""python3 muat_bps.py FOLDER_1_Data_Mentah_BPS > bps.sql   (butuh openpyxl; jalankan skema_bps.sql lebih dulu)"""
import sys,glob,os,openpyxl
A=sys.argv[1]
IND=[("jumlah_penduduk","Jumlah penduduk","ribu jiwa","Penduduk_Kepadatan",1),
("kepadatan","Kepadatan penduduk","jiwa per km2","Penduduk_Kepadatan",4),
("miskin_maret","Persentase penduduk miskin, Maret","persen","Penduduk_Miskin",7),
("miskin_september","Persentase penduduk miskin, September","persen","Penduduk_Miskin",8),
("rata_lama_sekolah","Rata-rata lama sekolah penduduk 15 tahun ke atas","tahun","Rata-rata_Lama_Sekolah",1),
("harapan_lama_sekolah","Harapan lama sekolah","tahun","Harapan_Lama_Sekolah",1),
("apm_sd","Angka partisipasi murni SD/sederajat","persen","APM",1),
("apm_smp","Angka partisipasi murni SMP/sederajat","persen","APM",2),
("apm_sm","Angka partisipasi murni SMA/SMK/sederajat","persen","APM",3)]
def angka(v):
    try: return float(str(v).replace(",","."))
    except ValueError: return None
def baku(n):
    n=" ".join(str(n).split()).upper().replace("KEP.","KEPULAUAN")
    return {"DKI JAKARTA":"DKI JAKARTA","D I YOGYAKARTA":"DI YOGYAKARTA","DAERAH ISTIMEWA YOGYAKARTA":"DI YOGYAKARTA","BANGKA BELITUNG":"KEPULAUAN BANGKA BELITUNG"}.get(n,n)
def baca(folder,th):
    f,=glob.glob(os.path.join(A,folder,f"*{th}.xlsx")); return list(openpyxl.load_workbook(f,data_only=True).worksheets[0].iter_rows(values_only=True))
prov=sorted({baku(r[0]) for t in(2023,2024,2025) for r in baca("APM",t) if r[0] and angka(r[1]) is not None and baku(r[0])!="INDONESIA"})
W={"INDONESIA":(1,"nasional",None)}
for i,p in enumerate(prov): W[p]=(100+i,"provinsi",None)
F={}; asing=set()
for k,(kode,_,_,folder,kol) in enumerate(IND,1):
    for th in(2023,2024,2025):
        kini=None
        for r in baca(folder,th):
            if not r[0] or len(r)<=kol: continue
            n=str(r[0]).strip(); b=baku(n); v=angka(r[kol])
            if b in W and (folder!="Harapan_Lama_Sekolah" or n.isupper()):
                w=b; kini=b if b!="INDONESIA" else None
            elif folder=="Harapan_Lama_Sekolah" and kini and r[kol] is not None:
                # Kabupaten di Papua muncul di provinsi lama dan baru; pakai baris yang ada nilainya, provinsi mengikuti tahun terbaru.
                w=(n,)
                if v is None: continue
                W[w]=(W[w][0] if w in W else 1000+len(W),"kabupaten_kota",W[kini][0])
            else:
                if v is not None: asing.add((folder,th,n))
                continue
            F[(W[w][0],k,th)]=v
if asing: print("Tidak dikenali:",sorted(asing),file=sys.stderr)
q=lambda s:"'"+str(s).replace("'","''")+"'"
print("BEGIN; SET search_path=bps;")
for w,(i,t,p) in sorted(W.items(),key=lambda x:x[1][0]): print(f"INSERT INTO dim_wilayah VALUES({i},{q(w if isinstance(w,str) else w[0])},{q(t)},{p or 'NULL'}) ON CONFLICT(wilayah_id) DO UPDATE SET nama=EXCLUDED.nama;")
for k,(a,b,c,_,_) in enumerate(IND,1): print(f"INSERT INTO dim_indikator VALUES({k},{q(a)},{q(b)},{q(c)}) ON CONFLICT(indikator_id) DO NOTHING;")
for (w,k,t),v in F.items(): print(f"INSERT INTO fakta_indikator VALUES({w},{k},{t},{'NULL' if v is None else v}) ON CONFLICT(wilayah_id,indikator_id,tahun) DO UPDATE SET nilai=EXCLUDED.nilai;")
print("COMMIT;")
