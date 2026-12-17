"""Menjalankan file .sql pada database SQLite dan mencetak hasilnya.
Pemakaian: python jalankan_sql.py database_review.db 02_klasifikasi_dan_perbaikan.sql"""
import sqlite3, sys
con = sqlite3.connect(sys.argv[1]); buf = ""
for line in open(sys.argv[2], encoding="utf-8"):
    buf += line
    if sqlite3.complete_statement(buf):
        cur = con.execute(buf)
        if cur.description:
            print(" | ".join(c[0] for c in cur.description))
            for r in cur: print("   ", " | ".join(map(str, r)))
        buf = ""
con.commit()
