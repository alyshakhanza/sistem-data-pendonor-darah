"""Langkah 4: memuat data penolakan (Jan-Agu 2026) ke database_review.db dan mengukur dampaknya.
Pemakaian:
  python 04_integrasi_penolakan.py "DATA TOLAK HB JAN-SEP 2026.xlsx" database_review.db kunci_pseudonim.key
Jalankan pada salinan. Kunci harus sama dengan yang dipakai membentuk tabel donor."""
import sys, re, hmac, hashlib, sqlite3
import pandas as pd
src, db, keyfile = sys.argv[1:4]
kunci = open(keyfile, "rb").read()

df = pd.read_excel(src, dtype={"NoDonor": str})
df["tgl"] = pd.to_datetime(df["TglPeriksa"])
n_berkas = len(df)
df = df[(df.tgl >= "2026-01-01") & (df.tgl < "2026-09-01")].copy()

no = df.NoDonor.map(lambda v: re.sub(r"\s+", "", str(v)).upper() if pd.notna(v) else "")
baku = no.str.fullmatch(r"\d{3}[A-Z]\d{6}|\d{8}")
bahan = [n if b else f"TOLAK-TIDAKBAKU|{i}" for n, b, i in zip(no, baku, df.index)]
idh = [hmac.new(kunci, s.encode(), hashlib.sha256).hexdigest()[:16] for s in bahan]

jk = df.JNSKELAMIN.map(lambda v: {"PRIA": "L", "WANITA": "P", "L": "L", "P": "P"}.get(str(v).strip().upper()))
gd = df.GOLDARAH.map(lambda v: str(v).strip().upper() if str(v).strip().upper() in {"A","B","AB","O"} else None)
aturan = {
    "JNSKELAMIN": jk.isna(), "GOLDARAH": gd.isna(), "ALSTLK": df.ALSTLK.isna(),
    "TENSI1": ~df.TENSI1.between(70, 250), "TENSI2": ~df.TENSI2.between(40, 150),
    "NADI": ~df.NADI.between(40, 200), "BRTBDN": ~df.BRTBDN.between(30, 200),
    "HasilHB": ~df.HasilHB.between(5, 20),
}
bad = pd.DataFrame(aturan)
catatan = [",".join(bad.columns[r]) or None for r in bad.to_numpy()]

con = sqlite3.connect(db)
con.execute("PRAGMA foreign_keys = ON")
if con.execute("SELECT 1 FROM sqlite_master WHERE name='penolakan'").fetchone():
    sys.exit("Tabel penolakan sudah ada. Pakai salinan baru.")
with con:
    con.execute("""
    CREATE TABLE penolakan (
      id_tolak         INTEGER PRIMARY KEY,
      id_hmac          TEXT NOT NULL,                       -- kunci penelusuran, selalu terisi
      id_donor         TEXT REFERENCES donor(id_donor),     -- NULL = belum pernah aftap pada periode ini
      tgl_periksa      TEXT NOT NULL CHECK (datetime(tgl_periksa) IS tgl_periksa),
      jenis_kelamin    TEXT CHECK (jenis_kelamin IN ('L','P')),
      golongan_darah   TEXT CHECK (golongan_darah IN ('A','B','AB','O')),
      -- tanpa CHECK rentang: nilai ekstrem bisa jadi justru alasan penolakan
      tensi1 INTEGER, tensi2 INTEGER, nadi INTEGER, berat_badan INTEGER, hb REAL, ht INTEGER,
      alasan_tolak     TEXT NOT NULL,
      asal_darah       TEXT,
      status_valid     INTEGER NOT NULL CHECK (status_valid IN (0,1)),
      catatan_validasi TEXT)""")
    donor = {r[0] for r in con.execute("SELECT id_donor FROM donor")}
    f = lambda v: None if pd.isna(v) else v
    con.executemany(
        """INSERT INTO penolakan(id_hmac,id_donor,tgl_periksa,jenis_kelamin,golongan_darah,tensi1,tensi2,nadi,
           berat_badan,hb,ht,alasan_tolak,asal_darah,status_valid,catatan_validasi) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(h, h if h in donor else None, t.strftime("%Y-%m-%d %H:%M:%S"), f(a), f(b), int(r.TENSI1), int(r.TENSI2),
          int(r.NADI), int(r.BRTBDN), float(r.HasilHB), int(r.HT), r.ALSTLK, f(r.AsalDrh), int(c is None), c)
         for h, t, a, b, c, r in zip(idh, df.tgl, jk, gd, catatan, df.itertuples())])
    con.execute("CREATE INDEX idx_tolak_donor ON penolakan(id_donor)")

def tampil(judul, sql):
    print(f"\n-- {judul}")
    for r in con.execute(sql): print("  ", *r, sep="  ")

print(f"baris di berkas: {n_berkas} | baris Jan-Agu: {len(df)}")
tampil("baris masuk", "SELECT COUNT(*) FROM penolakan")
tampil("baris tertaut ke donor / tidak", "SELECT COUNT(id_donor), COUNT(*)-COUNT(id_donor) FROM penolakan")
tampil("orang (hmac) unik / yang tertaut", "SELECT COUNT(DISTINCT id_hmac), COUNT(DISTINCT id_donor) FROM penolakan")
tampil("FK yatim (harus 0)", "SELECT COUNT(*) FROM penolakan p LEFT JOIN donor d USING(id_donor) WHERE p.id_donor IS NOT NULL AND d.id_donor IS NULL")
tampil("konflik jenis kelamin antarberkas", "SELECT COUNT(*) FROM penolakan p JOIN donor d USING(id_donor) WHERE p.jenis_kelamin <> d.jenis_kelamin")
tampil("konflik golongan darah antarberkas", "SELECT COUNT(*) FROM penolakan p JOIN donor d USING(id_donor) WHERE p.golongan_darah <> d.golongan_darah")
tampil("alasan penolakan", "SELECT alasan_tolak, COUNT(*), MIN(hb), MAX(hb) FROM penolakan GROUP BY 1 ORDER BY 2 DESC")
for k, v in bad.sum().items(): print(f"   gagal aturan {k}: {v}")
tampil("HT = 0", "SELECT COUNT(*) FROM penolakan WHERE ht = 0")
tampil("validitas penolakan: valid, total, persen", "SELECT SUM(status_valid), COUNT(*), ROUND(100.0*SUM(status_valid)/COUNT(*),2) FROM penolakan")
tampil("KPI-01 (tetap hanya aftap)", "SELECT SUM(status_valid), COUNT(*), ROUND(100.0*SUM(status_valid)/COUNT(*),2) FROM aftap")
tampil("bila keduanya dicampur (JANGAN dilaporkan sebagai KPI-01)", """SELECT SUM(s), COUNT(*), ROUND(100.0*SUM(s)/COUNT(*),2) FROM
  (SELECT status_valid s FROM aftap UNION ALL SELECT status_valid FROM penolakan)""")
tampil("KPI-02 diperluas: foreign_key_check (kosong = lulus)", "SELECT COUNT(*) FROM pragma_foreign_key_check")
