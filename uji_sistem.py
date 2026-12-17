"""Pengujian sistem: 20 skenario fungsional + pengukuran KPI-01..KPI-03.
Pemakaian: python uji_sistem.py <berkas.xlsx> <database.db> [kunci.key]"""
import sys, re, time, json, sqlite3, subprocess, tempfile, os, hashlib
import pandas as pd
SRC, DB = sys.argv[1], sys.argv[2]
KEY = sys.argv[3] if len(sys.argv)>3 else "kunci_pseudonim.key"
con = sqlite3.connect(DB); con.execute("PRAGMA foreign_keys=ON")
q1 = lambda s,*a: con.execute(s,a).fetchone()[0]
src = pd.read_excel(SRC, dtype={"NODONOR":str})
src = src[pd.to_datetime(src.TglAFTAP)<"2026-09-01"]
R = {"TENSI1":(70,250),"TENSI2":(40,150),"NADI":(40,200),"HASILHB":(5,20),"BRTBDN":(30,200),"UmurDonor":(17,100)}
hasil = []
def uji(kode, kelompok, nama, fn):
    try: ok, ket = fn()
    except Exception as e: ok, ket = False, f"error: {type(e).__name__}"
    hasil.append({"kode":kode,"kelompok":kelompok,"skenario":nama,"lulus":bool(ok),"keterangan":ket})

def rejected(sql, *a):
    try: con.execute("BEGIN"); con.execute(sql, a); con.execute("ROLLBACK"); return False
    except sqlite3.IntegrityError: con.execute("ROLLBACK"); return True

# A. Pemuatan
n_aftap = q1("select count(*) from aftap")
uji("A1","Pemuatan data","Jumlah record aftap sama dengan sumber periode Jan-Agu", lambda:(n_aftap==len(src), f"{n_aftap} vs {len(src)}"))
uji("A2","Pemuatan data","Seluruh tanggal berada pada Januari-Agustus 2026", lambda:(q1("select min(tgl_aftap)>='2026-01-01' and max(tgl_aftap)<'2026-09-01' from aftap")==1, f"{q1('select min(tgl_aftap) from aftap')[:10]} s.d. {q1('select max(tgl_aftap) from aftap')[:10]}"))
uji("A3","Pemuatan data","Setiap donor memiliki minimal satu aftap", lambda:(q1("select count(*) from donor d where not exists(select 1 from aftap a where a.id_donor=d.id_donor)")==0, f"{q1('select count(*) from donor')} donor"))
def a4():
    nomor = set(re.sub(r"\s+","",str(v)).upper() for v in src.NODONOR)
    teks = set()
    for t,c in [("donor","id_donor"),("aftap","asal_darah"),("aftap","kecamatan_asal"),("aftap","wilayah"),("aftap","catatan_validasi"),("aftap","jenis_kantong")]:
        teks |= {r[0] for r in con.execute(f"select distinct {c} from {t}") if r[0]}
    return (len(nomor & teks)==0, f"{len(nomor & teks)} nomor donor asli ditemukan di basis data")
uji("A4","Pemuatan data","Nomor donor asli tidak tersimpan di basis data", a4)
def a5():
    kol = {r[1].upper() for t in ("donor","aftap") for r in con.execute(f"pragma table_info({t})")}
    ada = kol & {"NODONOR","ALAMAT1","ALAMAT2","NMPKRJ","NAMA","TGL_LAHIR"}
    return (not ada, f"kolom identitas ditemukan: {sorted(ada) or 'tidak ada'}")
uji("A5","Pemuatan data","Kolom alamat, pekerjaan, dan identitas tidak ada pada skema", a5)

# B. Validasi
def b1():
    k = " or ".join(f"({c} is not null and {c} not between {lo} and {hi})" for c,lo,hi in [("tensi1",70,250),("tensi2",40,150),("nadi",40,200),("hb",5,20),("berat_badan",30,200),("umur",17,100)])
    n=q1(f"select count(*) from aftap where {k}"); return (n==0, f"{n} nilai di luar rentang")
uji("B1","Validasi data","Tidak ada nilai numerik di luar rentang wajar", b1)
def b2():
    kosong = pd.DataFrame({
     "JK": src.JNSKELAMIN.isna(), "GD": src.GOLDARAH.isna(), "WIL": src.NMWILAYAH.isna(), "KEC": src.NMKECAMATAN.isna(), "KTG": src.JnsKantong.isna()})
    out = pd.DataFrame({c: ~pd.to_numeric(src[c]).between(*R[c]) for c in R})
    indep = int((kosong.any(axis=1)|out.any(axis=1)).sum())
    n = q1("select count(*) from aftap where status_valid=0")
    return (n==indep, f"basis data {n}, hitungan independen {indep}")
uji("B2","Validasi data","Jumlah record tidak valid sama dengan hitungan independen dari sumber", b2)
uji("B3","Validasi data","Record bermasalah tidak dihapus dan memiliki catatan validasi", lambda:(q1("select count(*) from aftap where (status_valid=0)<>(catatan_validasi is not null)")==0 and n_aftap==len(src), "status dan catatan konsisten"))
def b4():
    rows = con.execute("select kecamatan_asal, kecamatan_baku from aftap where kecamatan_asal in ('KARANG PILANG','KARANGPILANG','Karang Pilang','DUKUH PAKIS','DUKUHPAKIS')").fetchall()
    baku = {r[1] for r in rows if r[0] and r[0].upper().replace(' ','')=='KARANGPILANG'}|set()
    baku2 = {r[1] for r in rows if r[0] and r[0].upper().replace(' ','')=='DUKUHPAKIS'}
    return (len(baku)==1 and len(baku2)==1, f"KARANG PILANG -> {sorted(baku)}; DUKUH PAKIS -> {sorted(baku2)}")
uji("B4","Validasi data","Variasi penulisan kecamatan diseragamkan menjadi satu nilai baku", b4)
uji("B5","Validasi data","Basis data menolak INSERT langsung dengan tensi tidak wajar (11140)", lambda:(rejected("insert into aftap(id_donor,tgl_aftap,tensi1,kategori_wilayah,status_valid) select id_donor,'2026-01-01 00:00:00',11140,'KOSONG',1 from donor limit 1"), "ditolak oleh CHECK"))

# C. Integritas relasi
uji("C1","Integritas relasi","PRAGMA foreign_key_check tidak melaporkan pelanggaran", lambda:(len(con.execute("pragma foreign_key_check").fetchall())==0, "0 pelanggaran"))
n_orphan = q1("select count(*) from aftap a left join donor d on d.id_donor=a.id_donor where d.id_donor is null")
uji("C2","Integritas relasi","Jumlah aftap tanpa donor induk = 0 (KPI-02)", lambda:(n_orphan==0, f"{n_orphan} record"))
uji("C3","Integritas relasi","INSERT aftap dengan donor yang tidak ada ditolak", lambda:(rejected("insert into aftap(id_donor,tgl_aftap,kategori_wilayah,status_valid) values ('donor_tidak_ada','2026-01-01 00:00:00','KOSONG',1)"), "ditolak oleh foreign key"))
uji("C4","Integritas relasi","DELETE donor yang masih memiliki aftap ditolak", lambda:(rejected("delete from donor where id_donor=(select id_donor from aftap limit 1)"), "ditolak oleh foreign key"))
def c5():
    s = src.assign(no=src.NODONOR.map(lambda v: re.sub(r"\s+","",str(v)).upper()))
    s = s[s.no.map(lambda x: bool(re.fullmatch(r"\d{3}[A-Z]\d{6}|\d{8}",x)))]
    kj = (s.groupby("no").JNSKELAMIN.nunique()>1).sum(); kg = (s.groupby("no").GOLDARAH.nunique()>1).sum()
    return (kj==0 and kg==0, f"konflik jenis kelamin {kj}, golongan darah {kg} pada {s.no.nunique()} nomor baku")
uji("C5","Integritas relasi","Satu nomor donor memiliki satu jenis kelamin dan satu golongan darah", c5)

# D. Tampilan ringkasan dan reprodusibilitas
uji("D1","Tampilan ringkasan","Ringkasan bulanan mencakup 8 bulan dan total sama dengan aftap", lambda:(q1("select count(*) from v_ringkasan_bulanan")==8 and q1("select sum(jumlah_aftap) from v_ringkasan_bulanan")==n_aftap, "8 bulan"))
uji("D2","Tampilan ringkasan","Ringkasan kecamatan hanya memuat kecamatan Surabaya (maks. 31)", lambda:(q1("select count(*) from v_ringkasan_kecamatan")<=31 and q1("select sum(jumlah_aftap) from v_ringkasan_kecamatan")==q1("select count(*) from aftap where kategori_wilayah='KECAMATAN_SURABAYA'"), f"{q1('select count(*) from v_ringkasan_kecamatan')} kecamatan"))
uji("D3","Tampilan ringkasan","Ringkasan golongan darah dan jenis kelamin menjumlah ke total aftap", lambda:(q1("select sum(jumlah_aftap) from v_ringkasan_golongan")==n_aftap, "total sama"))
uji("D4","Tampilan ringkasan","Riwayat donor: jumlah baris = jumlah donor dan frekuensi menjumlah ke total", lambda:(q1("select count(*) from v_riwayat_donor")==q1("select count(*) from donor") and q1("select sum(frekuensi) from v_riwayat_donor")==n_aftap, "konsisten"))
def d5():
    tmp = tempfile.mkdtemp(); db2 = os.path.join(tmp,"ulang.db")
    subprocess.run([sys.executable,"-I","muat_data.py",SRC,db2,KEY],check=True,capture_output=True)
    h = lambda p: hashlib.sha256("".join(sorted(r[0] for r in sqlite3.connect(p).execute("select id_donor||tgl_aftap||status_valid from aftap"))).encode()).hexdigest()
    return (h(DB)==h(db2), "pemuatan ulang menghasilkan isi identik")
uji("D5","Tampilan ringkasan","Pemuatan ulang menghasilkan basis data identik (reprodusibel)", d5)

lulus = sum(h["lulus"] for h in hasil)
# KPI-03
Q = {"Q1 ringkasan bulanan":"select * from v_ringkasan_bulanan",
     "Q2 ringkasan kecamatan":"select * from v_ringkasan_kecamatan",
     "Q3 ringkasan golongan":"select * from v_ringkasan_golongan",
     "Q4 donor dengan frekuensi tertinggi":"select * from v_riwayat_donor order by frekuensi desc limit 10",
     "Q5 filter golongan O, Gubeng, Mei-Juni":"select count(*) from aftap a join donor d on d.id_donor=a.id_donor where d.golongan_darah='O' and a.kecamatan_baku='GUBENG' and a.tgl_aftap between '2026-05-01' and '2026-06-30 23:59:59'",
     "Q6 pemeriksaan aftap tanpa donor":"select count(*) from aftap a left join donor d on d.id_donor=a.id_donor where d.id_donor is null"}
waktu = {}
for k,s in Q.items():
    t=[]
    for _ in range(10):
        a=time.perf_counter(); con.execute(s).fetchall(); t.append(time.perf_counter()-a)
    waktu[k]={"rata2":sum(t)/10,"maks":max(t)}
valid = q1("select sum(status_valid) from aftap")
out = {"uji":hasil,"lulus":lulus,"total":len(hasil),"persen_lulus":100*lulus/len(hasil),
       "kpi01":{"valid":valid,"total":n_aftap,"persen":100*valid/n_aftap},"kpi02":n_orphan,"kpi03":waktu}
json.dump(out,open("hasil_uji.json","w"),indent=1,ensure_ascii=False)
for h in hasil: print(h["kode"],"LULUS" if h["lulus"] else "GAGAL",h["skenario"],"|",h["keterangan"])
print(lulus,"/",len(hasil)); print(json.dumps(out["kpi01"]),out["kpi02"]); 
for k,v in waktu.items(): print(k,round(v["rata2"]*1000,2),"ms",round(v["maks"]*1000,2))
