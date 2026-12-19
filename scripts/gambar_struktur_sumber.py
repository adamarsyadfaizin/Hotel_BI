"""Menggambar struktur data sumber (hotels.csv) dan pemetaannya ke OLTP.

Input : data/raw/hotels.csv (nama kolom dan contoh isi dibaca langsung dari file)
Output: docs/gambar/struktur_data_sumber.png
        docs/gambar/sumber_ke_oltp.png
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "docs", "gambar")
with open(os.path.join(BASE, "data", "raw", "hotels.csv"), encoding="utf-8") as f:
    r = csv.DictReader(f)
    KOLOM = r.fieldnames
    semua = list(r)
BARIS = len(semua)
CONTOH = semua[14]          # satu booking utuh sebagai contoh isi
DUPLIKAT = BARIS - len({tuple(x.values()) for x in semua})

# tipe menurut data dictionary sumber
TEKS = {"hotel", "arrival_date_month", "meal", "country", "market_segment", "distribution_channel",
        "reserved_room_type", "assigned_room_type", "deposit_type", "agent", "company", "customer_type",
        "reservation_status"}
TIPE = {c: "teks" if c in TEKS else "angka" for c in KOLOM}
TIPE["reservation_status_date"] = "tanggal"

KELOMPOK = [  # (judul, warna, kolom)
    ("Hotel dan kamar", "#9DC3E6", ["hotel", "reserved_room_type", "assigned_room_type"]),
    ("Waktu pemesanan dan kedatangan", "#F4B183", [
        "lead_time", "arrival_date_year", "arrival_date_month", "arrival_date_week_number",
        "arrival_date_day_of_month"]),
    ("Lama menginap", "#C5E0B4", ["stays_in_weekend_nights", "stays_in_week_nights"]),
    ("Tamu", "#FFE699", ["adults", "children", "babies", "country", "is_repeated_guest", "previous_cancellations",
                         "previous_bookings_not_canceled", "customer_type"]),
    ("Cara memesan", "#D9C3E8", ["market_segment", "distribution_channel", "agent", "company",
                                 "days_in_waiting_list", "booking_changes"]),
    ("Harga dan layanan", "#F8CBAD", ["adr", "deposit_type", "meal", "required_car_parking_spaces",
                                      "total_of_special_requests"]),
    ("Hasil akhir booking", "#BDD7EE", ["is_canceled", "reservation_status", "reservation_status_date"]),
]
assert sorted(c for _, _, k in KELOMPOK for c in k) == sorted(KOLOM)
GARIS, ABU = "#404040", "#606060"


def ribu(n):
    return f"{n:,}".replace(",", ".")


def simpan(fig, nama):
    fig.savefig(os.path.join(OUT, nama), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("tersimpan", nama)


# ---------------------------------------------------------------- gambar 1
LH, W = 0.36, 8.6
fig, ax = plt.subplots(figsize=(15.5, 10.4))
ax.set_xlim(0, 18.6)
ax.set_ylim(-0.2, 12.4)
ax.axis("off")
ax.text(9.3, 12.1, "Struktur data sumber: hotels.csv", ha="center", fontsize=19, weight="bold")
ax.text(9.3, 11.6, f"1 tabel datar  |  {ribu(BARIS)} baris  |  {len(KOLOM)} kolom  |  1 baris = 1 booking",
        ha="center", fontsize=12.5, color=ABU)
ax.add_patch(FancyBboxPatch((0.1, 0.75), 18.4, 10.5, boxstyle="round,pad=0.05", fc="#FAFAFA", ec=GARIS, lw=1.6))


def blok(x, top, judul, warna, kolom):
    h = (len(kolom) + 1.25) * LH
    ax.add_patch(Rectangle((x, top - h), W, h, fc="white", ec=GARIS, lw=1.1))
    ax.add_patch(Rectangle((x, top - 1.1 * LH), W, 1.1 * LH, fc=warna, ec=GARIS, lw=1.1))
    ax.text(x + 0.12, top - 0.57 * LH, judul, va="center", fontsize=11.5, weight="bold")
    for i, c in enumerate(kolom):
        y = top - (i + 1.65) * LH
        ax.text(x + 0.5, y, str(KOLOM.index(c) + 1), va="center", ha="right", fontsize=9.5, color=ABU)
        ax.text(x + 0.7, y, c, va="center", fontsize=10.5)
        ax.text(x + 5.15, y, TIPE[c], va="center", fontsize=9.5, color="#2F5496")
        ax.text(x + W - 0.15, y, CONTOH[c], va="center", ha="right", fontsize=9.5, color=ABU, family="monospace")
    return top - h - 0.25


for x, isi in ((0.35, KELOMPOK[:4]), (9.65, KELOMPOK[4:])):
    ax.text(x + 0.5, 10.98, "No", ha="right", va="center", fontsize=9.5, weight="bold", color=ABU)
    ax.text(x + 0.7, 10.98, "Nama kolom", va="center", fontsize=9.5, weight="bold", color=ABU)
    ax.text(x + 5.15, 10.98, "Tipe", va="center", fontsize=9.5, weight="bold", color=ABU)
    ax.text(x + W - 0.15, 10.98, "Contoh isi (baris 15)", ha="right", va="center", fontsize=9.5, weight="bold", color=ABU)
    y = 10.75
    for judul, warna, kolom in isi:
        y = blok(x, y, judul, warna, kolom)
ax.add_patch(Rectangle((9.65, 0.95), W, y - 0.95, fc="#FFF8E5", ec="#C8A03C", lw=1.1))
ax.text(9.8, y - 0.2, "Yang tidak ada di sumber", va="top", fontsize=11.5, weight="bold")
ax.text(9.8, y - 0.65,
        "- Tidak ada primary key atau nomor booking\n"
        f"  ({ribu(DUPLIKAT)} baris adalah ulangan persis baris lain)\n"
        "- Tidak ada relasi, semua teks ditulis berulang di tiap baris\n"
        "- Tidak ada tanggal pemesanan, hanya lead_time\n"
        "- Tanggal kedatangan terpecah menjadi tahun, bulan, hari\n"
        "- Data kosong ditulis sebagai teks 'NULL' atau 'NA'",
        va="top", fontsize=10.1, linespacing=1.42)
ax.text(9.3, 0.3, "Nomor = urutan kolom di file CSV. Warna hanya pengelompokan supaya mudah dibaca, di file aslinya "
        "semua kolom ada di satu tabel.", ha="center", fontsize=10, color=ABU)
simpan(fig, "struktur_data_sumber.png")

# ---------------------------------------------------------------- gambar 2
TETAP, UBAH, MASTER, LEPAS = "#FFFFFF", "#FFE699", "#9DC3E6", "#E0E0E0"
PETA = {  # kolom sumber: (jenis, perubahan, tujuan di OLTP)
    "hotel": (MASTER, "nama diganti hotel_id", "hotel"),
    "is_canceled": (LEPAS, "tidak disimpan, bisa dihitung dari reservation_status", "-"),
    "lead_time": (UBAH, "disimpan, dan dipakai menghitung booking_date", "booking.lead_time, booking_date"),
    "arrival_date_year": (UBAH, "tiga kolom digabung menjadi satu DATE", "booking.arrival_date"),
    "arrival_date_month": (UBAH, "nama bulan diubah ke angka lalu digabung", "booking.arrival_date"),
    "arrival_date_week_number": (LEPAS, "tidak disimpan, bisa dihitung dari tanggal", "-"),
    "arrival_date_day_of_month": (UBAH, "digabung menjadi satu DATE", "booking.arrival_date"),
    "stays_in_weekend_nights": (TETAP, "nama kolom dipendekkan", "booking.stays_weekend_nights"),
    "stays_in_week_nights": (TETAP, "nama kolom dipendekkan", "booking.stays_week_nights"),
    "adults": (TETAP, "tetap; total tamu 0 dibuang (180 baris)", "booking.adults"),
    "children": (UBAH, "'NA' menjadi 0 (4 baris)", "booking.children"),
    "babies": (TETAP, "tetap", "booking.babies"),
    "meal": (MASTER, "'Undefined' menjadi SC (1.169 baris)", "meal_plan"),
    "country": (MASTER, "'NULL' menjadi UNK (488), 'CN' menjadi CHN (1.279)", "country"),
    "market_segment": (MASTER, "nama diganti segment_id", "market_segment"),
    "distribution_channel": (MASTER, "nama diganti channel_id", "distribution_channel"),
    "is_repeated_guest": (UBAH, "0/1 menjadi BOOLEAN", "booking.is_repeated_guest"),
    "previous_cancellations": (TETAP, "tetap", "booking.previous_cancellations"),
    "previous_bookings_not_canceled": (TETAP, "tetap", "booking.previous_bookings_not_canceled"),
    "reserved_room_type": (MASTER, "kode kamar menjadi foreign key", "room_type"),
    "assigned_room_type": (MASTER, "kode kamar menjadi foreign key", "room_type"),
    "booking_changes": (TETAP, "tetap", "booking.booking_changes"),
    "deposit_type": (MASTER, "nama diganti deposit_type_id", "deposit_type"),
    "agent": (MASTER, "'NULL' menjadi NULL asli (16.340)", "agent"),
    "company": (MASTER, "'NULL' menjadi NULL asli (112.593)", "company"),
    "days_in_waiting_list": (TETAP, "tetap", "booking.days_in_waiting_list"),
    "customer_type": (MASTER, "nama diganti customer_type_id", "customer_type"),
    "adr": (UBAH, "nilai negatif menjadi 0 (1 baris)", "booking.adr"),
    "required_car_parking_spaces": (TETAP, "tetap", "booking.required_car_parking_spaces"),
    "total_of_special_requests": (TETAP, "tetap", "booking.total_of_special_requests"),
    "reservation_status": (TETAP, "tetap, dibatasi 3 nilai (CHECK)", "booking.reservation_status"),
    "reservation_status_date": (UBAH, "teks menjadi DATE", "booking.reservation_status_date"),
}
assert list(PETA) == KOLOM
fig, ax = plt.subplots(figsize=(15.5, 13.4))
ax.set_xlim(0, 18.6)
ax.set_ylim(-1.2, 35.6)
ax.axis("off")
ax.text(9.3, 35.1, "Dari data sumber ke database OLTP: apa saja yang diubah", ha="center", fontsize=19, weight="bold")
KOTAK = [(0.2, 5.3, "Kolom di hotels.csv"), (6.2, 6.4, "Yang dilakukan"), (13.3, 5.1, "Tujuan di hotel_oltp")]
for x, w, judul in KOTAK:
    ax.add_patch(Rectangle((x, 33.1), w, 1.0, fc="#1F3864", ec=GARIS))
    ax.text(x + 0.15, 33.6, judul, va="center", fontsize=12, weight="bold", color="white")
for i, c in enumerate(KOLOM):
    y = 32.4 - i
    warna, apa, tujuan = PETA[c]
    teks3 = f"tabel {tujuan} + FK di booking" if warna == MASTER else tujuan
    for (x, w, _), t in zip(KOTAK, (c, apa, teks3)):
        ax.add_patch(Rectangle((x, y - 0.4), w, 0.82, fc=warna, ec=GARIS, lw=0.8))
        ax.text(x + 0.15, y, t, va="center", fontsize=10.3, color=ABU if warna == LEPAS else "black")
    for a, b in ((5.5, 6.2), (12.6, 13.3)):
        ax.annotate("", (b, y), (a, y), arrowprops=dict(arrowstyle="->", color="#2F5496", lw=1.3))
for x, warna, t in ((0.2, TETAP, "isi tetap"), (3.4, UBAH, "isi atau bentuk diubah"), (8.1, MASTER, "dipisah ke tabel master"),
                    (13.3, LEPAS, "tidak disimpan")):
    ax.add_patch(Rectangle((x, -0.35), 0.55, 0.6, fc=warna, ec=GARIS, lw=0.8))
    ax.text(x + 0.7, -0.05, t, va="center", fontsize=11)
ax.text(0.2, -1.0, "Kolom baru yang tidak ada di sumber: booking_id (primary key), booking_date, created_at, updated_at, "
        "agent_tier, continent, hotel_type, location, dan nama lengkap negara.", va="center", fontsize=10.3, color=ABU)
simpan(fig, "sumber_ke_oltp.png")
