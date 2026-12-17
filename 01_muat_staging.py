"""Langkah 1: menyalin nilai MENTAH (sebelum dikosongkan) ke tabel staging, di SALINAN database.
Pemakaian:
  python 01_muat_staging.py "DATA DONOR JAN-SEP2026.xlsx" database_donor.db database_review.db
database_donor.db tidak diubah. database_review.db dibuat baru."""
import sys, os, re, shutil, sqlite3
import pandas as pd
src, db_asli, db_kerja = sys.argv[1:4]
if os.path.exists(db_kerja):
    sys.exit(f"{db_kerja} sudah ada. Hapus atau pakai nama lain, supaya log lama tidak tertimpa.")

df = pd.read_excel(src, dtype={"NODONOR": str})
df["tgl"] = pd.to_datetime(df["TglAFTAP"])
df = df[(df.tgl >= "2026-01-01") & (df.tgl < "2026-09-01")].copy()

semu = {"", "-", "--", ".", "..", "?", "NA", "N/A", "NULL", "NONE", "#N/A"}
def bersih(v):
    if pd.isna(v): return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return None if s.upper() in semu else s
jk = {"PRIA":"L","LAKI-LAKI":"L","LAKI LAKI":"L","L":"L","WANITA":"P","PEREMPUAN":"P","P":"P"}
def gol(v):
    s = (bersih(v) or "").upper()
    return s if s in {"A","B","AB","O"} else None

out = pd.DataFrame({
    "id_aftap": range(1, len(df) + 1),
    "tgl_cek": df.tgl.dt.strftime("%Y-%m-%d %H:%M:%S").values,
    "jk": df.JNSKELAMIN.map(lambda v: jk.get((bersih(v) or "").upper())).values,
    "gd": df.GOLDARAH.map(gol).values,
    "umur": df.UmurDonor.values, "tensi1": df.TENSI1.values, "tensi2": df.TENSI2.values,
    "nadi": df.NADI.values, "hb": df.HASILHB.values, "berat_badan": df.BRTBDN.values,
})
shutil.copyfile(db_asli, db_kerja)
con = sqlite3.connect(db_kerja)
out.to_sql("aftap_mentah", con, index=False)
beda = con.execute("""SELECT COUNT(*) FROM aftap a LEFT JOIN aftap_mentah m USING(id_aftap)
                      WHERE m.tgl_cek IS NOT a.tgl_aftap""").fetchone()[0]
if beda or len(out) != con.execute("SELECT COUNT(*) FROM aftap").fetchone()[0]:
    con.close(); os.remove(db_kerja)
    sys.exit(f"BERHENTI: baris Excel tidak sejajar dengan id_aftap ({beda} beda). Cek versi berkas.")
con.execute("CREATE UNIQUE INDEX idx_mentah ON aftap_mentah(id_aftap)")
con.commit()
print(f"OK: {len(out)} baris mentah dimuat ke {db_kerja}, sejajar dengan aftap.")
