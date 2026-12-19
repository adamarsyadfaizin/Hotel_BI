"""Membuat data/oltp/00_seed_country.sql: kode ISO-3 -> nama negara dan benua.

Kode negara diambil dari kolom country pada hotels.csv. Nama dan benua dari pustaka
pycountry / pycountry-convert. Beberapa kode khusus diberi nilai manual.
"""
import csv
import os
import sys

import pycountry
import pycountry_convert as pc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "data", "raw", "hotels.csv")
OUT = os.path.join(ROOT, "data", "oltp", "00_seed_country.sql")

BENUA = {"AF": "Africa", "AS": "Asia", "EU": "Europe", "NA": "North America",
         "SA": "South America", "OC": "Oceania", "AN": "Antarctica"}
# Kode yang tidak dikenali pustaka atau perlu nama khusus
MANUAL = {
    "TMP": ("East Timor (kode lama)", "Asia"),
    "ATA": ("Antarctica", "Antarctica"),
    "ATF": ("French Southern Territories", "Antarctica"),
    "UMI": ("United States Minor Outlying Islands", "Oceania"),
    "TUR": ("Turkey", "Asia"),            # nama lama, nanti diganti (demo SCD Type 1)
    "UNK": ("Unknown", "Unknown"),        # pengganti NULL
}

kode = set()
with open(CSV, newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        kode.add(row["country"])
kode.discard("NULL")
kode.discard("CN")   # CN = kode 2 huruf untuk China, dibersihkan menjadi CHN
kode.add("CHN")
kode.add("UNK")

baris = []
for k in sorted(kode):
    if k in MANUAL:
        nama, benua = MANUAL[k]
    else:
        c = pycountry.countries.get(alpha_3=k)
        if c is None:
            sys.exit(f"kode tidak dikenal: {k}")
        nama = getattr(c, "common_name", None) or c.name
        try:
            benua = BENUA[pc.country_alpha2_to_continent_code(c.alpha_2)]
        except KeyError:
            benua = "Unknown"
    nama = nama.replace("'", "''")
    baris.append(f"('{k}', '{nama}', '{benua}')")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("-- Data master negara (dibuat oleh scripts/buat_seed_negara.py)\n")
    f.write("INSERT INTO country (country_code, country_name, continent) VALUES\n")
    f.write(",\n".join(baris) + ";\n")
print(len(baris), "negara ->", OUT)
