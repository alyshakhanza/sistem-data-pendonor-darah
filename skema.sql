-- Skema basis data donor darah UTD PMI Kota Surabaya (prototipe lokal, SQLite)
PRAGMA foreign_keys = ON;

CREATE TABLE donor (
    id_donor       TEXT PRIMARY KEY,                       -- kunci buatan: HMAC-SHA256(NODONOR), 16 heksadesimal
    jenis_kelamin  TEXT CHECK (jenis_kelamin IN ('L','P')),
    golongan_darah TEXT CHECK (golongan_darah IN ('A','B','AB','O')),
    nomor_baku     INTEGER NOT NULL CHECK (nomor_baku IN (0,1))  -- 1 bila format nomor donor dikenali
);

CREATE TABLE aftap (
    id_aftap        INTEGER PRIMARY KEY,
    id_donor        TEXT NOT NULL REFERENCES donor(id_donor),
    tgl_aftap       TEXT NOT NULL,                          -- ISO 8601
    umur            INTEGER CHECK (umur IS NULL OR umur BETWEEN 17 AND 100),
    tensi1          INTEGER CHECK (tensi1 IS NULL OR tensi1 BETWEEN 70 AND 250),
    tensi2          INTEGER CHECK (tensi2 IS NULL OR tensi2 BETWEEN 40 AND 150),
    nadi            INTEGER CHECK (nadi   IS NULL OR nadi   BETWEEN 40 AND 200),
    hb              REAL    CHECK (hb     IS NULL OR hb     BETWEEN 5 AND 20),
    berat_badan     INTEGER CHECK (berat_badan IS NULL OR berat_badan BETWEEN 30 AND 200),
    jenis_kantong   TEXT,
    asal_darah      TEXT,
    wilayah         TEXT,
    kecamatan_asal  TEXT,                                   -- sesuai sumber
    kecamatan_baku  TEXT,                                   -- hasil penyeragaman
    kategori_wilayah TEXT NOT NULL CHECK (kategori_wilayah IN
        ('KECAMATAN_SURABAYA','LUAR_SURABAYA','LABEL_ARAH','LAIN_LAIN','KOSONG','TIDAK_DIKENAL')),
    status_valid    INTEGER NOT NULL CHECK (status_valid IN (0,1)),
    catatan_validasi TEXT                                   -- daftar atribut bermasalah
);

CREATE INDEX idx_aftap_donor ON aftap(id_donor);
CREATE INDEX idx_aftap_tgl   ON aftap(tgl_aftap);
CREATE INDEX idx_aftap_kec   ON aftap(kecamatan_baku);

-- Tampilan ringkasan data (RF-06)
CREATE VIEW v_ringkasan_bulanan AS
SELECT substr(tgl_aftap,1,7) AS bulan, COUNT(*) AS jumlah_aftap,
       COUNT(DISTINCT id_donor) AS donor_unik,
       ROUND(100.0*SUM(status_valid)/COUNT(*),2) AS persen_valid
FROM aftap GROUP BY 1;

CREATE VIEW v_ringkasan_kecamatan AS
SELECT kecamatan_baku AS kecamatan, COUNT(*) AS jumlah_aftap,
       COUNT(DISTINCT id_donor) AS donor_unik
FROM aftap WHERE kategori_wilayah='KECAMATAN_SURABAYA'
GROUP BY 1;

CREATE VIEW v_ringkasan_golongan AS
SELECT d.golongan_darah, d.jenis_kelamin, COUNT(*) AS jumlah_aftap,
       COUNT(DISTINCT a.id_donor) AS donor_unik
FROM aftap a JOIN donor d ON d.id_donor=a.id_donor
GROUP BY 1,2;

CREATE VIEW v_riwayat_donor AS
SELECT id_donor, COUNT(*) AS frekuensi, MIN(tgl_aftap) AS pertama, MAX(tgl_aftap) AS terakhir
FROM aftap GROUP BY id_donor;
