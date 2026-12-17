-- Langkah 2: klasifikasi 2.439 record bermasalah + usulan perbaikan + log perubahan.
-- Jalankan pada database_review.db (hasil 01_muat_staging.py), satu kali.
-- Tabel aftap TIDAK pernah di-UPDATE. Koreksi hanya berlaku lewat view v_aftap_terkoreksi,
-- dan hanya setelah usulan berstatus 'disetujui'.
BEGIN;

-- A. Profil tiap record tidak valid
CREATE TABLE klasifikasi AS
WITH riwayat AS (   -- nilai lain milik donor yang sama
  SELECT a.id_donor,
    COUNT(DISTINCT CASE WHEN a.kategori_wilayah IN ('KECAMATAN_SURABAYA','LUAR_SURABAYA') THEN a.kecamatan_baku END) n_kec,
    MAX(CASE WHEN a.kategori_wilayah IN ('KECAMATAN_SURABAYA','LUAR_SURABAYA') THEN a.kecamatan_baku END) kec,
    AVG(a.berat_badan) bb_lain,   -- rata-rata berat badan WAJAR donor ini di kunjungan lain
    COUNT(DISTINCT a.wilayah) n_wil, MAX(a.wilayah) wil,
    COUNT(DISTINCT m.jk) n_jk, MAX(m.jk) jk,
    COUNT(DISTINCT m.gd) n_gd, MAX(m.gd) gd
  FROM aftap a JOIN aftap_mentah m USING(id_aftap)
  GROUP BY a.id_donor
),
f AS (
  SELECT a.id_aftap, a.catatan_validasi, m.*, r.*,
    (a.kategori_wilayah = 'KOSONG') k_kec,
    (a.wilayah IS NULL) k_wil, (m.jk IS NULL) k_jk, (m.gd IS NULL) k_gd,
    (m.umur NOT BETWEEN 17 AND 100) b_umur,
    (m.tensi1 NOT BETWEEN 70 AND 250) b_t1,
    (m.tensi2 NOT BETWEEN 40 AND 150) b_t2,
    (m.nadi NOT BETWEEN 40 AND 200) b_nadi,
    (m.hb NOT BETWEEN 5 AND 20) b_hb,
    (m.berat_badan NOT BETWEEN 30 AND 200) b_bb
  FROM aftap a JOIN aftap_mentah m USING(id_aftap)
  JOIN riwayat r ON r.id_donor = a.id_donor
  WHERE a.status_valid = 0
),
g AS (
  SELECT *,
    k_kec + k_wil + k_jk + k_gd AS n_kosong,
    b_umur + b_t1 + b_t2 + b_nadi + b_hb + b_bb AS n_luar,
    -- ada kolom kosong yang riwayatnya bertentangan
    ((k_kec AND n_kec > 1) OR (k_wil AND n_wil > 1) OR (k_jk AND n_jk > 1) OR (k_gd AND n_gd > 1)) bentrok,
    -- ada kolom kosong yang sama sekali tidak punya sumber di riwayat
    ((k_kec AND n_kec = 0) OR (k_wil AND n_wil = 0) OR (k_jk AND n_jk = 0) OR (k_gd AND n_gd = 0)) tanpa_sumber,
    -- semua nilai di luar rentang bernilai 0
    ((NOT b_umur OR umur = 0) AND (NOT b_t1 OR tensi1 = 0) AND (NOT b_t2 OR tensi2 = 0)
     AND (NOT b_nadi OR nadi = 0) AND (NOT b_hb OR hb = 0) AND (NOT b_bb OR berat_badan = 0)) semua_nol,
    -- semua nilai di luar rentang negatif, dan wajar bila tanda minus dibuang
    ((NOT b_umur) AND (NOT b_hb)
     AND (NOT b_t1 OR (tensi1 < 0 AND -tensi1 BETWEEN 70 AND 250))
     AND (NOT b_t2 OR (tensi2 < 0 AND -tensi2 BETWEEN 40 AND 150))
     AND (NOT b_nadi OR (nadi < 0 AND -nadi BETWEEN 40 AND 200))
     AND (NOT b_bb OR (berat_badan < 0 AND -berat_badan BETWEEN 30 AND 200))) semua_minus,
    -- hanya tensi yang salah, dan keduanya wajar bila ditukar
    ((b_t1 OR b_t2) AND NOT b_umur AND NOT b_nadi AND NOT b_hb AND NOT b_bb
     AND tensi2 BETWEEN 70 AND 250 AND tensi1 BETWEEN 40 AND 150) tertukar,
    -- hanya berat badan yang salah, dan wajar bila dibagi 10 (mis. 618 -> 61,8)
    (b_bb AND b_umur + b_t1 + b_t2 + b_nadi + b_hb = 0
     AND berat_badan > 200 AND berat_badan / 10.0 BETWEEN 30 AND 200) koma
  FROM f
)
SELECT *,
  CASE
    WHEN n_kosong > 0 AND n_luar > 0 THEN 'C1 kosong + di luar rentang'
    WHEN n_kosong > 0 AND tanpa_sumber THEN 'A3 kosong, tidak ada sumber'
    WHEN n_kosong > 0 AND bentrok      THEN 'A2 kosong, riwayat bertentangan'
    WHEN n_kosong > 0                  THEN 'A1 kosong, ada kandidat dari riwayat'
    WHEN semua_nol   THEN 'B1 angka 0 sebagai pengganti kosong'
    WHEN semua_minus THEN 'B2 dugaan salah tanda minus'
    WHEN tertukar    THEN 'B3 dugaan sistolik-diastolik tertukar'
    WHEN koma AND abs(berat_badan / 10.0 - bb_lain) <= 5 THEN 'B4 dugaan koma hilang, cocok dgn riwayat'
    WHEN koma        THEN 'B5 dugaan koma hilang, tanpa riwayat pendukung'
    ELSE 'B6 angka tidak wajar lain'
  END AS akar_masalah
FROM g;

-- B. Log perubahan (hanya bisa ditambah)
CREATE TABLE log_perubahan (
  id_log     INTEGER PRIMARY KEY,
  id_usulan  INTEGER NOT NULL,
  waktu      TEXT NOT NULL DEFAULT (datetime('now')),
  status_lama TEXT, status_baru TEXT NOT NULL,
  oleh       TEXT, bukti TEXT
);
CREATE TRIGGER log_tolak_update BEFORE UPDATE ON log_perubahan
  BEGIN SELECT RAISE(ABORT, 'log_perubahan tidak boleh diubah'); END;
CREATE TRIGGER log_tolak_delete BEFORE DELETE ON log_perubahan
  BEGIN SELECT RAISE(ABORT, 'log_perubahan tidak boleh dihapus'); END;

-- C. Usulan perbaikan
CREATE TABLE usulan_koreksi (
  id_usulan  INTEGER PRIMARY KEY,
  id_aftap   INTEGER NOT NULL REFERENCES aftap(id_aftap),
  kolom      TEXT NOT NULL,
  nilai_asal TEXT,
  nilai_usul TEXT NOT NULL,
  aturan     TEXT NOT NULL,
  status     TEXT NOT NULL DEFAULT 'menunggu' CHECK (status IN ('menunggu','disetujui','ditolak')),
  oleh       TEXT, bukti TEXT,
  CHECK (status = 'menunggu' OR (length(trim(coalesce(oleh,''))) > 0 AND length(trim(coalesce(bukti,''))) > 0))
);

INSERT INTO usulan_koreksi (id_aftap, kolom, nilai_asal, nilai_usul, aturan)
SELECT id_aftap, 'kecamatan_baku', NULL, kec, 'A1' FROM klasifikasi WHERE akar_masalah LIKE 'A1%' AND k_kec
UNION ALL SELECT id_aftap, 'wilayah', NULL, wil, 'A1' FROM klasifikasi WHERE akar_masalah LIKE 'A1%' AND k_wil
UNION ALL SELECT id_aftap, 'jenis_kelamin', NULL, jk, 'A1' FROM klasifikasi WHERE akar_masalah LIKE 'A1%' AND k_jk
UNION ALL SELECT id_aftap, 'golongan_darah', NULL, gd, 'A1' FROM klasifikasi WHERE akar_masalah LIKE 'A1%' AND k_gd
UNION ALL SELECT id_aftap, 'tensi1', tensi1, -tensi1, 'B2' FROM klasifikasi WHERE akar_masalah LIKE 'B2%' AND b_t1
UNION ALL SELECT id_aftap, 'tensi2', tensi2, -tensi2, 'B2' FROM klasifikasi WHERE akar_masalah LIKE 'B2%' AND b_t2
UNION ALL SELECT id_aftap, 'nadi', nadi, -nadi, 'B2' FROM klasifikasi WHERE akar_masalah LIKE 'B2%' AND b_nadi
UNION ALL SELECT id_aftap, 'berat_badan', berat_badan, -berat_badan, 'B2' FROM klasifikasi WHERE akar_masalah LIKE 'B2%' AND b_bb
UNION ALL SELECT id_aftap, 'tensi1', tensi1, tensi2, 'B3' FROM klasifikasi WHERE akar_masalah LIKE 'B3%'
UNION ALL SELECT id_aftap, 'tensi2', tensi2, tensi1, 'B3' FROM klasifikasi WHERE akar_masalah LIKE 'B3%'
UNION ALL SELECT id_aftap, 'berat_badan', berat_badan, berat_badan / 10.0, substr(akar_masalah,1,2)
  FROM klasifikasi WHERE substr(akar_masalah,1,2) IN ('B4','B5');

CREATE INDEX idx_usulan ON usulan_koreksi(id_aftap, kolom, status);

CREATE TRIGGER usulan_catat AFTER UPDATE OF status ON usulan_koreksi
BEGIN
  INSERT INTO log_perubahan (id_usulan, status_lama, status_baru, oleh, bukti)
  VALUES (NEW.id_usulan, OLD.status, NEW.status, NEW.oleh, NEW.bukti);
END;

-- D. Yang tidak bisa diperbaiki dari data yang ada: dipisahkan beserta alasannya
CREATE TABLE tidak_bisa_diperbaiki AS
SELECT id_aftap, akar_masalah, catatan_validasi,
  CASE substr(akar_masalah,1,2)
    WHEN 'A2' THEN 'Donor yang sama punya lebih dari satu nilai; memilih salah satu berarti menebak'
    WHEN 'A3' THEN 'Tidak ada nilai lain dari donor yang sama; perlu formulir asli atau petugas UTD'
    WHEN 'B1' THEN 'Nilai 0 berarti tidak tercatat; hasil ukur aslinya tidak diketahui'
    WHEN 'B6' THEN 'Tidak ada pola koreksi yang pasti; perlu dicocokkan dengan formulir asli'
    WHEN 'C1' THEN 'Ada kolom kosong sekaligus angka tidak wajar; perlu formulir asli'
  END AS alasan
FROM klasifikasi
WHERE substr(akar_masalah,1,2) IN ('A2','A3','B1','B6','C1');

-- E. Tampilan terkoreksi: hanya memakai usulan yang DISETUJUI
CREATE VIEW v_aftap_terkoreksi AS
WITH ok AS (SELECT * FROM usulan_koreksi WHERE status = 'disetujui'),
v AS (
  SELECT a.id_aftap, a.id_donor, a.tgl_aftap, a.umur,
    COALESCE((SELECT CAST(nilai_usul AS INTEGER) FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='tensi1'), a.tensi1) tensi1,
    COALESCE((SELECT CAST(nilai_usul AS INTEGER) FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='tensi2'), a.tensi2) tensi2,
    COALESCE((SELECT CAST(nilai_usul AS INTEGER) FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='nadi'), a.nadi) nadi,
    a.hb,
    COALESCE((SELECT CAST(nilai_usul AS REAL) FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='berat_badan'), a.berat_badan) berat_badan,
    a.jenis_kantong,
    COALESCE((SELECT nilai_usul FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='wilayah'), a.wilayah) wilayah,
    COALESCE((SELECT nilai_usul FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='kecamatan_baku'), a.kecamatan_baku) kecamatan,
    COALESCE((SELECT nilai_usul FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='jenis_kelamin'), m.jk) jenis_kelamin,
    COALESCE((SELECT nilai_usul FROM ok WHERE ok.id_aftap=a.id_aftap AND kolom='golongan_darah'), m.gd) golongan_darah
  FROM aftap a JOIN aftap_mentah m USING(id_aftap)
)
SELECT *,
  (umur IS NOT NULL AND tensi1 IS NOT NULL AND tensi2 IS NOT NULL AND nadi IS NOT NULL
   AND hb IS NOT NULL AND berat_badan IS NOT NULL AND jenis_kantong IS NOT NULL
   AND wilayah IS NOT NULL AND kecamatan IS NOT NULL
   AND jenis_kelamin IS NOT NULL AND golongan_darah IS NOT NULL) AS status_valid
FROM v;

COMMIT;

-- F. Hasil
SELECT akar_masalah, COUNT(*) AS jumlah FROM klasifikasi GROUP BY 1 ORDER BY 1;
SELECT COUNT(*) AS total_bermasalah FROM klasifikasi;
SELECT SUM(status_valid) AS valid_sekarang, COUNT(*) AS total,
       ROUND(100.0*SUM(status_valid)/COUNT(*), 2) AS kpi01_persen FROM v_aftap_terkoreksi;

-- Cara menyetujui satu usulan setelah dicek ke formulir/petugas (contoh, jangan dijalankan massal):
-- UPDATE usulan_koreksi SET status='disetujui', oleh='nama petugas', bukti='no. formulir / tanggal cek'
-- WHERE id_usulan = 1;
