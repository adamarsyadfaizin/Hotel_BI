"""Menggambar diagram star schema DW (schema dw pada hotel_dw) dari metadata kolom.

Input : scripts/metadata/kolom_dw.tsv  (tabel, urutan, kolom, tipe, kunci, nullable)
Output: docs/gambar/star_schema_dw.png
"""
import csv
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(BASE, "scripts", "metadata", "kolom_dw.tsv")
OUT = os.path.join(BASE, "docs", "gambar", "star_schema_dw.png")

cols = defaultdict(list)
with open(TSV, encoding="utf-8") as f:
    for t, _, c, typ, key, _ in csv.reader(f, delimiter="\t"):
        cols[t].append((c, typ, key))

LH = 0.30          # tinggi satu baris
W = 4.3            # lebar kotak
pos = {
    # baris atas: dimensi
    "dim_date": (0.0, 31.0), "dim_hotel": (5.2, 31.0), "dim_agent": (10.4, 31.0),
    "dim_market_segment": (15.6, 31.0),
    # baris tengah: tabel fakta
    "fact_daily_occupancy": (0.0, 22.5), "fact_booking": (7.6, 22.5),
    "fact_booking_lifecycle": (15.2, 22.5),
    # baris bawah: dimensi
    "dim_country": (0.0, 9.0), "dim_distribution_channel": (5.2, 9.0),
    "dim_room_type": (10.4, 9.0), "dim_booking_profile": (15.6, 9.0),
}
FACT_COLOR, DIM_COLOR = "#F4B183", "#9DC3E6"
fact_type = {"fact_booking": "Transactional", "fact_daily_occupancy": "Periodic snapshot",
             "fact_booking_lifecycle": "Accumulating snapshot"}

fig, ax = plt.subplots(figsize=(20, 24))
ax.set_xlim(-0.5, 20.5)
ax.set_ylim(5.8, 33.5)
ax.axis("off")
box = {}
NOTES = {
    "dim_agent": "SCD Type 2: agent_tier (valid_from, valid_to, is_current)\nSCD Type 1: agent_name",
    "dim_country": "SCD Type 0: country_code, continent\nSCD Type 1: country_name",
    "dim_hotel": "SCD Type 0: hotel_type, location\nSCD Type 1: hotel_name",
    "dim_booking_profile": "Junk dimension (meal, deposit,\ncustomer type, guest status)",
    "dim_date": "Role-playing: booking, arrival, cancel,\ncheck-in, check-out",
}


def draw(t):
    x, top = pos[t]
    rows = cols[t]
    W = 4.3 if not t.startswith("fact") else 4.9
    h = (len(rows) + 1.4) * LH
    y = top - h
    is_fact = t.startswith("fact")
    color = FACT_COLOR if is_fact else DIM_COLOR
    ax.add_patch(FancyBboxPatch((x, y), W, h, boxstyle="round,pad=0.02", fc="white", ec="#404040", lw=1.2))
    ax.add_patch(FancyBboxPatch((x, top - 1.2 * LH), W, 1.2 * LH, boxstyle="round,pad=0.02", fc=color, ec="#404040", lw=1.2))
    title = t + (f"  [{fact_type[t]}]" if is_fact else "")
    ax.text(x + 0.1, top - 0.6 * LH, title, va="center", fontsize=9.5, weight="bold")
    for i, (c, typ, key) in enumerate(rows):
        yy = top - (i + 1.9) * LH
        mark = key.replace("UQ", "").strip(",")
        ax.text(x + 0.1, yy, (mark or "").ljust(3), va="center", fontsize=7.5, color="#C00000", family="monospace")
        ax.text(x + 0.55, yy, c, va="center", fontsize=8, weight="bold" if mark else "normal")
        ax.text(x + W - 0.1, yy, typ.lower(), va="center", ha="right", fontsize=7, color="#606060")
    if t in NOTES:
        ax.text(x + 0.05, y - 0.25, NOTES[t], va="top", fontsize=7.8, color="#1F3864", style="italic")
    box[t] = (x, y, W, h, top)


for t in pos:
    draw(t)


def anchor(t, side):
    x, y, w, h, top = box[t]
    return {"top": (x + w / 2, top), "bottom": (x + w / 2, y), "left": (x, (y + top) / 2),
            "right": (x + w, (y + top) / 2)}[side]


links = [
    ("fact_booking", "dim_date", "booking_date_key\narrival_date_key"),
    ("fact_booking", "dim_hotel", ""), ("fact_booking", "dim_agent", ""),
    ("fact_booking", "dim_market_segment", ""),
    ("fact_booking", "dim_country", ""), ("fact_booking", "dim_distribution_channel", ""),
    ("fact_booking", "dim_room_type", "reserved / assigned"), ("fact_booking", "dim_booking_profile", ""),
    ("fact_daily_occupancy", "dim_date", ""), ("fact_daily_occupancy", "dim_hotel", ""),
    ("fact_booking_lifecycle", "dim_hotel", ""), ("fact_booking_lifecycle", "dim_agent", ""),
    ("fact_booking_lifecycle", "dim_market_segment", ""),
    ("fact_booking_lifecycle", "dim_date", "5 peran tanggal"),
]
colors = {"fact_booking": "#C55A11", "fact_daily_occupancy": "#548235", "fact_booking_lifecycle": "#7030A0"}
for f, d, label in links:
    up = pos[d][1] > pos[f][1]
    p1 = anchor(f, "top" if up else "bottom")
    p2 = anchor(d, "bottom" if up else "top")
    ax.annotate("", xy=p2, xytext=p1,
                arrowprops=dict(arrowstyle="-|>", color=colors[f], lw=1.3, alpha=0.85,
                                connectionstyle="arc3,rad=0.0"))
    if label:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        ax.text(mx, my, label, fontsize=7.5, color=colors[f], ha="center", va="center",
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.5))

ax.text(10.0, 33.2, "Star Schema Data Warehouse hotel_dw (schema dw) - Kelompok 2", ha="center",
        fontsize=15, weight="bold")
ax.text(10.0, 32.6, "Oranye = tabel fakta, biru = dimensi.  PK = primary key, FK = foreign key.  "
        "Panah: fakta -> dimensi (many-to-one)", ha="center", fontsize=10, color="#404040")
fig.savefig(OUT, dpi=130, bbox_inches="tight", facecolor="white")
print("tersimpan", OUT)
