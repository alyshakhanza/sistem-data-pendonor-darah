PAKET PROTOTIPE DATABASE DONOR UTD PMI SURABAYA (Januari-Agustus 2026)

skema.sql         : tabel donor & aftap, CHECK, foreign key, indeks, 4 view ringkasan
muat_data.py      : validasi + penyeragaman + kunci donor (HMAC) + pemuatan ke SQLite
uji_sistem.py     : 20 skenario uji + pengukuran KPI-01..03
database_donor.db : hasil pemuatan (68.882 donor, 108.593 aftap) - tanpa nomor donor asli
hasil_uji.json / statistik_muat.json : sumber angka Bab III


  python muat_data.py DATA_DONOR_JAN-SEP2026.xlsx database_donor.db kunci_pseudonim.key
  python uji_sistem.py DATA_DONOR_JAN-SEP2026.xlsx database_donor.db kunci_pseudonim.key

