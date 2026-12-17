"""Validasi, penyeragaman, pemisahan entitas, dan pemuatan data donor ke SQLite.
Pemakaian: python muat_data.py <berkas.xlsx> <database.db> [kunci.key]
Nomor donor asli TIDAK disimpan; hanya HMAC-SHA256 (kunci buatan)."""
import sys, os, re, hmac, hashlib, secrets, sqlite3, json
import pandas as pd

SRC, DB = sys.argv[1], sys.argv[2]
KEYFILE = sys.argv[3] if len(sys.argv) > 3 else "kunci_pseudonim.key"
PERIODE = ("2026-01-01", "2026-09-01")      # Januari-Agustus 2026
RENTANG = {"TENSI1": (70,250), "TENSI2": (40,150), "NADI": (40,200),
           "HASILHB": (5,20), "BRTBDN": (30,200), "UmurDonor": (17,100)}
SEMU = {"", "-", "--", ".", "..", "?", "NA", "N/A", "NULL", "NONE", "#N/A"}
KEC_SBY = ["ASEMROWO","BENOWO","BUBUTAN","BULAK","DUKUH PAKIS","GAYUNGAN","GENTENG","GUBENG",
 "GUNUNG ANYAR","JAMBANGAN","KARANG PILANG","KENJERAN","KREMBANGAN","LAKARSANTRI","MULYOREJO",
 "PABEAN CANTIAN","PAKAL","RUNGKUT","SAMBIKEREP","SAWAHAN","SEMAMPIR","SIMOKERTO","SUKOLILO",
 "SUKOMANUNGGAL","TAMBAKSARI","TANDES","TEGALSARI","TENGGILIS MEJOYO","WIYUNG","WONOCOLO","WONOKROMO"]
def kunci_cocok(s): return re.sub(r"[^A-Z]", "", s.upper().replace("CANTIKAN","CANTIAN"))
PETA_KEC = {kunci_cocok(k): k for k in KEC_SBY}
ARAH = {"TIMUR","BARAT","UTARA","SELATAN","PUSAT"}

def bersih(v):
    if pd.isna(v): return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return None if s.upper() in SEMU else s

def baku_kecamatan(v):
    s = bersih(v)
    if s is None: return None, "KOSONG"
    u = s.upper()
    if kunci_cocok(u) in PETA_KEC: return PETA_KEC[kunci_cocok(u)], "KECAMATAN_SURABAYA"
    if u in ARAH: return u, "LABEL_ARAH"
    if u in {"LAIN LAIN","LAIN-LAIN","LAINNYA"}: return "LAIN LAIN", "LAIN_LAIN"
    if u in {"LUAR SURABAYA","SIDOARJO","GRESIK","MOJOKERTO","BANGKALAN"}: return u, "LUAR_SURABAYA"
    return u, "TIDAK_DIKENAL"

def pola_nomor_baku(s):
    return bool(re.fullmatch(r"\d{3}[A-Z]\d{6}", s) or re.fullmatch(r"\d{8}", s))

def main():
    if os.path.exists(KEYFILE): kunci = open(KEYFILE,"rb").read()
    else:
        kunci = secrets.token_bytes(32); open(KEYFILE,"wb").write(kunci)
    df = pd.read_excel(SRC, dtype={"NODONOR": str})
    n_sumber = len(df)
    df["tgl"] = pd.to_datetime(df["TglAFTAP"], errors="coerce")
    df = df[(df.tgl >= PERIODE[0]) & (df.tgl < PERIODE[1])].copy()
    stat = {"baris_berkas": n_sumber, "baris_periode": len(df)}

    # --- kunci buatan donor
    df["no"] = df["NODONOR"].map(lambda v: re.sub(r"\s+","",str(v)).upper() if pd.notna(v) else "")
    df["nomor_baku"] = df["no"].map(pola_nomor_baku).astype(int)
    # nomor tidak baku diperlakukan sebagai donor tersendiri per baris (tidak dipaksa cocok)
    df["bahan"] = [n if b else f"TIDAKBAKU|{i}" for n,b,i in zip(df.no, df.nomor_baku, df.index)]
    df["id_donor"] = df["bahan"].map(lambda s: hmac.new(kunci, s.encode(), hashlib.sha256).hexdigest()[:16])

    # --- atribut donor
    jk = {"PRIA":"L","LAKI-LAKI":"L","LAKI LAKI":"L","L":"L","WANITA":"P","PEREMPUAN":"P","P":"P"}
    df["jk"] = df["JNSKELAMIN"].map(lambda v: jk.get((bersih(v) or "").upper()))
    df["gd"] = df["GOLDARAH"].map(lambda v: (bersih(v) or "").upper() if (bersih(v) or "").upper() in {"A","B","AB","O"} else None)

    # --- validasi
    ck, st = [], []
    kb = df["NMKECAMATAN"].map(baku_kecamatan)
    df["kec_baku"] = [a for a,_ in kb]; df["kat"] = [b for _,b in kb]
    num = {}
    for c,(lo,hi) in RENTANG.items():
        v = pd.to_numeric(df[c], errors="coerce")
        num[c] = v.where(v.between(lo,hi))
        df[c+"_bad"] = ~v.between(lo,hi)
    req = {"JNSKELAMIN": df.jk.isna(), "GOLDARAH": df.gd.isna(),
           "NMWILAYAH": df["NMWILAYAH"].map(bersih).isna(),
           "NMKECAMATAN": df["kat"].eq("KOSONG"),
           "JnsKantong": df["JnsKantong"].map(bersih).isna()}
    bad = pd.DataFrame({**{k:v for k,v in req.items()}, **{c:df[c+"_bad"] for c in RENTANG}})
    df["valid"] = (~bad.any(axis=1)).astype(int)
    df["catatan"] = bad.apply(lambda r: ",".join(r.index[r]) or None, axis=1)

    con = sqlite3.connect(DB); con.execute("PRAGMA foreign_keys=ON")
    con.executescript(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"skema.sql")).read())
    donor = df.sort_values("tgl").drop_duplicates("id_donor")[["id_donor","jk","gd","nomor_baku"]]
    # satu donor satu baris; atribut diambil dari kejadian pertama (konflik diuji terpisah)
    con.executemany("INSERT INTO donor VALUES (?,?,?,?)", donor.itertuples(index=False, name=None))
    rows = []
    for r, t1,t2,nd,hb,bb,um in zip(df.itertuples(), num["TENSI1"],num["TENSI2"],num["NADI"],num["HASILHB"],num["BRTBDN"],num["UmurDonor"]):
        f = lambda x: None if pd.isna(x) else (float(x) if x!=int(x) else int(x))
        rows.append((r.id_donor, r.tgl.strftime("%Y-%m-%d %H:%M:%S"), f(um), f(t1), f(t2), f(nd), None if pd.isna(hb) else float(hb), f(bb),
                     bersih(r.JnsKantong), bersih(r.AsalDrh), bersih(r.NMWILAYAH), bersih(r.NMKECAMATAN), r.kec_baku, r.kat, r.valid, r.catatan))
    con.executemany("""INSERT INTO aftap(id_donor,tgl_aftap,umur,tensi1,tensi2,nadi,hb,berat_badan,jenis_kantong,asal_darah,
        wilayah,kecamatan_asal,kecamatan_baku,kategori_wilayah,status_valid,catatan_validasi) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    con.commit()

    stat.update({"donor": con.execute("select count(*) from donor").fetchone()[0],
                 "aftap": con.execute("select count(*) from aftap").fetchone()[0],
                 "valid": int(df.valid.sum()),
                 "kec_unik_sebelum": int(df["NMKECAMATAN"].map(bersih).nunique()),
                 "kec_unik_sesudah": int(df["kec_baku"].nunique()),
                 "nomor_tidak_baku": int((df.nomor_baku==0).sum()),
                 "kategori": df.kat.value_counts().to_dict(),
                 "atribut_bermasalah": {k:int(v.sum()) for k,v in bad.items()},
                 "kolom_dibuang": ["NODONOR (diganti kunci buatan)","ALAMAT1","ALAMAT2","NMPKRJ"]})
    json.dump(stat, open("statistik_muat.json","w"), indent=1, ensure_ascii=False)
    print(json.dumps(stat, indent=1, ensure_ascii=False))
main()
