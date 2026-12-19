"""Menggambar ERD OLTP hotel_oltp (schema public) dari metadata kolom.

Input : scripts/metadata/kolom_oltp.tsv  (tabel, urutan, kolom, tipe, kunci, nullable)
Output: docs/gambar/erd_oltp_diagram.png
"""
import csv
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(BASE, "scripts", "metadata", "kolom_oltp.tsv")
OUT = os.path.join(BASE, "docs", "gambar", "erd_oltp_diagram.png")

cols = defaultdict(list)
with open(TSV, encoding="utf-8") as f:
    for t, _, c, typ, key, _ in csv.reader(f, delimiter="\t"):
        cols[t].append((c, typ, key))

LH = 0.30          # tinggi satu baris
W = 4.3            # lebar kotak
pos = {
    "hotel": (0.0, 31.0), "country": (5.2, 31.0), "agent": (10.4, 31.0), "company": (15.6, 31.0),
    "booking": (7.6, 26.0),
    "meal_plan": (0.0, 26.0), "market_segment": (0.0, 21.5), "room_type": (15.2, 26.0),
    "distribution_channel": (15.2, 21.5),
    "deposit_type": (0.0, 16.0), "customer_type": (15.2, 16.0),
}
FACT_COLOR, DIM_COLOR = "#F4B183", "#9DC3E6"
fact_type = {"booking": "tabel transaksi"}

fig, ax = plt.subplots(figsize=(20, 16))
ax.set_xlim(-0.5, 20.5)
ax.set_ylim(13.0, 33.5)
ax.axis("off")
box = {}
NOTES = {"agent": "agent_tier diubah tahunan oleh" + chr(10) + "prosedur update_agent_tier(tahun)"}


def draw(t):
    x, top = pos[t]
    rows = cols[t]
    W = 4.3 if t != "booking" else 5.6
    h = (len(rows) + 1.4) * LH
    y = top - h
    is_fact = t == "booking"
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


links = [(c, ref, "") for c, ref in [
    ("booking", "hotel"), ("booking", "country"), ("booking", "agent"), ("booking", "company"),
    ("booking", "meal_plan"), ("booking", "market_segment"), ("booking", "room_type"),
    ("booking", "distribution_channel"), ("booking", "deposit_type"), ("booking", "customer_type")]]
links[6] = ("booking", "room_type", "reserved / assigned")
colors = {"booking": "#2F5496"}
for f, d, label in links:
    dx = pos[d][0] - pos[f][0]
    if pos[d][1] > pos[f][1]:
        p1, p2 = anchor(f, "top"), anchor(d, "bottom")
    elif dx < 0:
        p1, p2 = anchor(f, "left"), anchor(d, "right")
    else:
        p1, p2 = anchor(f, "right"), anchor(d, "left")
    ax.annotate("", xy=p2, xytext=p1,
                arrowprops=dict(arrowstyle="-|>", color=colors[f], lw=1.3, alpha=0.85,
                                connectionstyle="arc3,rad=0.0"))
    if label:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        ax.text(mx, my, label, fontsize=7.5, color=colors[f], ha="center", va="center",
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.5))

ax.text(10.0, 33.2, "ERD Database OLTP hotel_oltp (3NF) - Kelompok 2", ha="center",
        fontsize=15, weight="bold")
ax.text(10.0, 32.6, "Oranye = tabel transaksi, biru = tabel master.  PK = primary key, FK = foreign key.  "
        "Panah: booking -> master (many-to-one)", ha="center", fontsize=10, color="#404040")
fig.savefig(OUT, dpi=130, bbox_inches="tight", facecolor="white")
print("tersimpan", OUT)
