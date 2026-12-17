-- Langkah 3: uji integritas relasi. Jalankan pada SALINAN database_donor.db.
-- Bagian A hanya membaca. Bagian B menyisipkan data uji lalu ROLLBACK (tidak ada yang tersimpan).

-- ===== A. Kondisi data =====
WITH uji(id, pemeriksaan, harapan, aktual, jenis) AS (
  SELECT 'T01','PK donor duplikat',0,(SELECT COUNT(*)-COUNT(DISTINCT id_donor) FROM donor),'wajib'
  UNION ALL SELECT 'T02','PK aftap duplikat',0,(SELECT COUNT(*)-COUNT(DISTINCT id_aftap) FROM aftap),'wajib'
  UNION ALL SELECT 'T03','PK donor NULL',0,(SELECT COUNT(*) FROM donor WHERE id_donor IS NULL),'wajib'
  UNION ALL SELECT 'T04','FK yatim: aftap tanpa donor',0,(SELECT COUNT(*) FROM aftap a LEFT JOIN donor d USING(id_donor) WHERE d.id_donor IS NULL),'wajib'
  UNION ALL SELECT 'T05','Kardinalitas: donor tanpa aftap',0,(SELECT COUNT(*) FROM donor d WHERE NOT EXISTS (SELECT 1 FROM aftap a WHERE a.id_donor=d.id_donor)),'wajib'
  UNION ALL SELECT 'T06','Kardinalitas: baris hasil JOIN',108593,(SELECT COUNT(*) FROM aftap JOIN donor USING(id_donor)),'wajib'
  UNION ALL SELECT 'T07','Kardinalitas: donor dgn >1 kecamatan',0,(SELECT COUNT(*) FROM (SELECT id_donor FROM aftap GROUP BY 1 HAVING COUNT(DISTINCT kecamatan_asal)>1)),'wajib'
  UNION ALL SELECT 'T08','Wajib kosong: tgl_aftap',0,(SELECT COUNT(*) FROM aftap WHERE tgl_aftap IS NULL),'wajib'
  UNION ALL SELECT 'T09','Wajib kosong: jenis_kelamin (tabel donor)',0,(SELECT COUNT(*) FROM donor WHERE jenis_kelamin IS NULL),'wajib'
  UNION ALL SELECT 'T10','Wajib kosong: golongan_darah (tabel donor)',0,(SELECT COUNT(*) FROM donor WHERE golongan_darah IS NULL),'wajib'
  UNION ALL SELECT 'T11','Wajib kosong: wilayah',0,(SELECT COUNT(*) FROM aftap WHERE wilayah IS NULL),'wajib'
  UNION ALL SELECT 'T12','Wajib kosong: kecamatan_baku',0,(SELECT COUNT(*) FROM aftap WHERE kecamatan_baku IS NULL),'wajib'
  UNION ALL SELECT 'T13','Wajib kosong: jenis_kantong',0,(SELECT COUNT(*) FROM aftap WHERE jenis_kantong IS NULL),'wajib'
  UNION ALL SELECT 'T14','Tanggal di luar Jan-Agu 2026',0,(SELECT COUNT(*) FROM aftap WHERE tgl_aftap < '2026-01-01' OR tgl_aftap >= '2026-09-01'),'wajib'
  UNION ALL SELECT 'T15','Format tanggal tidak sah',0,(SELECT COUNT(*) FROM aftap WHERE datetime(tgl_aftap) IS NOT tgl_aftap),'wajib'
  UNION ALL SELECT 'T16','Status valid tetapi ada catatan masalah',0,(SELECT COUNT(*) FROM aftap WHERE status_valid=1 AND catatan_validasi IS NOT NULL),'wajib'
  UNION ALL SELECT 'T17','Status tidak valid tanpa catatan',0,(SELECT COUNT(*) FROM aftap WHERE status_valid=0 AND catatan_validasi IS NULL),'wajib'
  UNION ALL SELECT 'T18','Kategori KOSONG vs isi kecamatan tidak cocok',0,(SELECT COUNT(*) FROM aftap WHERE (kategori_wilayah='KOSONG') <> (kecamatan_baku IS NULL)),'wajib'
  UNION ALL SELECT 'T19','Sistolik <= diastolik',0,(SELECT COUNT(*) FROM aftap WHERE tensi1 <= tensi2),'tinjau'
  UNION ALL SELECT 'T20','Donor sama, hari sama, >1 aftap (nomor baku)',0,(SELECT COUNT(*) FROM (SELECT 1 FROM aftap JOIN donor USING(id_donor) WHERE nomor_baku=1 GROUP BY id_donor, date(tgl_aftap) HAVING COUNT(*)>1)),'tinjau'
  UNION ALL SELECT 'T21','Jeda < 56 hari, keduanya non-aferesis',0,(SELECT COUNT(*) FROM (
      SELECT julianday(date(tgl_aftap)) - julianday(date(LAG(tgl_aftap) OVER w)) jeda,
             jenis_kantong k, LAG(jenis_kantong) OVER w k0
      FROM aftap JOIN donor USING(id_donor) WHERE nomor_baku=1
      WINDOW w AS (PARTITION BY id_donor ORDER BY tgl_aftap))
      WHERE jeda < 56 AND k NOT LIKE 'Apheresis%' AND k0 NOT LIKE 'Apheresis%'),'tinjau'
  UNION ALL SELECT 'T22','Nilai mirip nomor HP di kolom kecamatan',0,(SELECT COUNT(*) FROM aftap
      WHERE length(kecamatan_asal) >= 10 AND kecamatan_asal NOT GLOB '*[^0-9]*'
        AND (kecamatan_asal GLOB '08*' OR kecamatan_asal GLOB '8*' OR kecamatan_asal GLOB '628*')),'wajib'
)
SELECT id, pemeriksaan, harapan, aktual,
  CASE WHEN aktual = harapan THEN 'LULUS' WHEN jenis = 'tinjau' THEN 'TINJAU' ELSE 'GAGAL' END AS status
FROM uji;

-- ===== B. Uji negatif: apakah skema MENOLAK data yang salah? (harapan: 0 baris masuk) =====
-- N01 foreign key pada koneksi yang lupa mengaktifkan PRAGMA (default SQLite)
PRAGMA foreign_keys = OFF;
BEGIN;
INSERT INTO aftap(id_donor,tgl_aftap,kategori_wilayah,status_valid) VALUES ('uji_yatim','2026-01-01 00:00:00','KOSONG',0);
SELECT 'N01' AS id, 'aftap yatim, PRAGMA foreign_keys OFF' AS pemeriksaan, 0 AS harapan, COUNT(*) AS aktual,
       CASE WHEN COUNT(*)=0 THEN 'LULUS' ELSE 'GAGAL' END AS status FROM aftap WHERE id_donor='uji_yatim';
ROLLBACK;
PRAGMA foreign_keys = ON;

-- N02 tanggal berupa teks sembarang
BEGIN;
INSERT OR IGNORE INTO aftap(id_donor,tgl_aftap,kategori_wilayah,status_valid)
  SELECT id_donor,'besok sore','KOSONG',0 FROM donor LIMIT 1;
SELECT 'N02' AS id, 'tgl_aftap = ''besok sore''' AS pemeriksaan, 0 AS harapan, COUNT(*) AS aktual,
       CASE WHEN COUNT(*)=0 THEN 'LULUS' ELSE 'GAGAL' END AS status FROM aftap WHERE tgl_aftap='besok sore';
ROLLBACK;

-- N03 primary key donor NULL
BEGIN;
INSERT OR IGNORE INTO donor VALUES (NULL,'L','O',1);
SELECT 'N03' AS id, 'donor dengan id_donor NULL' AS pemeriksaan, 0 AS harapan, COUNT(*) AS aktual,
       CASE WHEN COUNT(*)=0 THEN 'LULUS' ELSE 'GAGAL' END AS status FROM donor WHERE id_donor IS NULL;
ROLLBACK;

-- N04 record ditandai valid padahal atribut wajib kosong
BEGIN;
INSERT OR IGNORE INTO aftap(id_donor,tgl_aftap,kategori_wilayah,status_valid)
  SELECT id_donor,'2026-01-01 00:00:01','KOSONG',1 FROM donor LIMIT 1;
SELECT 'N04' AS id, 'status_valid=1, atribut wajib kosong' AS pemeriksaan, 0 AS harapan, COUNT(*) AS aktual,
       CASE WHEN COUNT(*)=0 THEN 'LULUS' ELSE 'GAGAL' END AS status FROM aftap WHERE tgl_aftap='2026-01-01 00:00:01' AND status_valid=1 AND wilayah IS NULL;
ROLLBACK;

-- N05 nilai di luar rentang (kontrol: ini memang harus ditolak oleh CHECK)
BEGIN;
INSERT OR IGNORE INTO aftap(id_donor,tgl_aftap,tensi1,kategori_wilayah,status_valid)
  SELECT id_donor,'2026-01-01 00:00:02',11140,'KOSONG',0 FROM donor LIMIT 1;
SELECT 'N05' AS id, 'tensi1 = 11140' AS pemeriksaan, 0 AS harapan, COUNT(*) AS aktual,
       CASE WHEN COUNT(*)=0 THEN 'LULUS' ELSE 'GAGAL' END AS status FROM aftap WHERE tensi1=11140;
ROLLBACK;
