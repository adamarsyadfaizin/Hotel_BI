# Hotel Booking - Business Intelligence

Proyek ini merupakan tugas akhir mata kuliah Business Intelligence dengan topik hotel. Data booking dua hotel di Portugal dimuat ke database OLTP, diproses melalui ETL Pentaho ke data warehouse, lalu ditampilkan dalam dashboard Power BI untuk memantau pendapatan, pembatalan, dan hunian kamar.

## Nama Kelompok

Kelompok 2

- Moch. Adam Arsyad F. (244107020164)
- Bintang Pancahaya P. (244107020115)
- Rafazl Radana D. (244107020082)
- Muchammad Ibrahim A. A (244107020062)
- Anthea Amodia Syaffah A. (244107020024)

## Teknologi yang digunakan

- PostgreSQL 16 untuk database OLTP dan data warehouse
- Pentaho Data Integration 10.2 untuk proses ETL
- Microsoft Power BI untuk visualisasi dan analisis data

## Dataset

Dataset yang dipakai adalah **Hotel Booking Demand**, berisi 119.390 booking di Resort Hotel (Algarve) dan City Hotel (Lisbon) dengan tanggal kedatangan Juli 2015 sampai Agustus 2017. Setelah 180 booking tanpa tamu dibuang, tersisa 119.210 booking.

Sumber: Antonio, N., de Almeida, A., & Nunes, L. (2019). *Hotel booking demand datasets*. Data in Brief, 22, 41–49. Lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). File `hotels.csv` diambil dari [TidyTuesday, 11 Februari 2020](https://github.com/rfordatascience/tidytuesday/tree/main/data/2020/2020-02-11).

## Struktur OLTP

Database `hotel_oltp` berbentuk 3NF: satu tabel transaksi `booking` dan 10 tabel master.

![ERD OLTP](docs/gambar/erd_oltp_diagram.png)

## Struktur data warehouse

Database `hotel_dw` berbentuk star schema dengan 8 tabel dimensi dan 3 tabel fakta.

| Tabel | Keterangan |
|---|---|
| dim_date | Kalender 2013–2017: hari, minggu, bulan, kuartal, dan tahun |
| dim_hotel | Nama, tipe, dan lokasi hotel |
| dim_country | Negara asal tamu dan benuanya |
| dim_agent | Agen perjalanan beserta riwayat tier-nya |
| dim_room_type | Tipe kamar, dipakai untuk kamar yang dipesan dan kamar yang diberikan |
| dim_market_segment | Segmen pasar |
| dim_distribution_channel | Channel distribusi |
| dim_booking_profile | Gabungan atribut kecil booking, seperti paket makan, deposit, dan tipe pelanggan |
| fact_booking | Transactional: satu baris per booking |
| fact_daily_occupancy | Periodic snapshot: satu baris per hotel per hari |
| fact_booking_lifecycle | Accumulating snapshot: satu baris per booking, diperbarui saat statusnya berubah |

![Star schema data warehouse](docs/gambar/star_schema_dw.png)

## Proses ETL

ETL terdiri dari enam transformation yang dijalankan berurutan oleh satu job. Dimensi dimuat lebih dulu (P1–P3) supaya tabel fakta (P4–P6) bisa mengambil surrogate key-nya.

Step Pentaho yang banyak dipakai adalah Table Input untuk membaca data, Calculator dan User Defined Java Expression untuk menghitung kolom turunan, Database Lookup untuk mencari key dimensi, Filter Rows untuk memisahkan data baru dan data yang berubah, serta Table Output, Update, dan Insert/Update untuk menyimpan hasilnya. Setiap transformation hanya memakai step yang dibutuhkan.

### P1 - Extract dan Dimensi Umum

Data booking diambil dari OLTP, jumlah malam dan tamunya dihitung, lalu disimpan ke `stg.booking`. Tabel staging ini dikosongkan setiap kali ETL berjalan. Transformation yang sama membuat kalender `dim_date` dan mengisi `dim_hotel`, `dim_room_type`, `dim_market_segment`, `dim_distribution_channel`, dan `dim_booking_profile` menggunakan Insert/Update.

![P1 Extract dan Dimensi Umum](docs/gambar/p1_extract_dan_dimensi_umum.png)

### P2 - Dim Country

Setiap negara dari OLTP dicari di `dim_country`. Negara yang belum ada langsung ditambahkan. Kalau namanya berubah, nama lama ditimpa (SCD Type 1). Kolom `continent` tidak ikut diperbarui walaupun sumbernya berubah (SCD Type 0).

![P2 Dim Country](docs/gambar/p2_dim_country.png)

### P3 - Dim Agent

Setiap agen dibandingkan dengan versi aktifnya di `dim_agent`. Agen baru ditambahkan dan perubahan nama ditimpa (SCD Type 1). Kalau tier-nya berubah, versi lama ditutup lalu versi baru ditambahkan mulai tanggal efektif (SCD Type 2).

![P3 Dim Agent](docs/gambar/p3_dim_agent.png)

### P4 - Fact Booking

Booking dari staging dicek ke `fact_booking`, dan hanya booking baru yang diproses. Pendapatan kamar dihitung, lalu key setiap dimensi diambil dengan Database Lookup sebelum data disimpan.

![P4 Fact Booking](docs/gambar/p4_fact_booking.png)

Khusus `dim_agent`, lookup juga mencocokkan tanggal booking dengan `valid_from` dan `valid_to`. Dengan begitu setiap booking terhubung ke tier agen yang berlaku pada saat booking dibuat.

![Lookup dim_agent berdasarkan tanggal booking](docs/gambar/lookup_scd2.png)

### P5 - Fact Daily Occupancy

Booking yang berstatus Check-Out digandakan sebanyak malam menginapnya dengan Clone Row, lalu dijumlahkan per hotel per hari. Kedatangan, kepulangan, booking baru, dan pembatalan dihitung dengan Memory Group By, kemudian digabung ke kalender setiap hotel dengan Stream Lookup. Setiap hotel tetap punya satu baris per hari walaupun tidak ada aktivitas.

![P5 Fact Daily Occupancy](docs/gambar/p5_fact_daily_occupancy.png)

### P6 - Fact Booking Lifecycle

Tanggal penting setiap booking (booking, kedatangan, check-out, batal, atau no-show) dihitung beserta selisih harinya. Booking baru ditambahkan sebagai baris baru. Kalau status booking lama berubah, baris yang sama diperbarui.

![P6 Fact Booking Lifecycle](docs/gambar/p6_fact_booking_lifecycle.png)

### Job ETL

`Job_ETL_Hotel.kjb` menjalankan P1 sampai P6 berurutan. Kalau salah satu gagal, job langsung berhenti di "ETL gagal" dan transformation berikutnya tidak dijalankan.

![Job ETL Hotel](docs/gambar/job_etl_pentaho.png)

Hasil Pentaho sudah dibandingkan baris per baris dengan ETL versi SQL di `data/data_warehouse/04_etl_procedures.sql`, dan tidak ada perbedaan di 11 tabel. Job yang dijalankan ulang juga tidak membuat data dobel.

## Slowly Changing Dimension

Perubahan data pada bagian ini adalah simulasi, karena dataset aslinya tidak memuat riwayat nama negara maupun tier agen. Screenshot diambil saat pengujian dengan ETL versi SQL.

### SCD Type 0 dan Type 1

SCD Type 0 dipakai untuk kolom yang tidak boleh berubah, sedangkan SCD Type 1 menimpa nilai lama tanpa menyimpan riwayat. Di OLTP, nama Turkey diubah menjadi Türkiye dan benuanya diubah dari Asia menjadi Europe. Setelah ETL, nama di `dim_country` ikut berubah, tetapi benuanya tetap Asia.

![SCD Type 0 dan Type 1 pada dim_country](docs/gambar/scd1_dim_country.png)

### SCD Type 2

SCD Type 2 menyimpan riwayat perubahan tier agen. Tier dievaluasi setiap akhir tahun berdasarkan jumlah booking. Contohnya, Agent 7 berubah dari Bronze menjadi Gold mulai 1 Januari 2016, lalu menjadi Platinum mulai 1 Januari 2017. Ketiga versinya tetap tersimpan, dan hanya versi terakhir yang aktif.

![SCD Type 2 pada dim_agent](docs/gambar/scd2_dim_agent.png)

## Key Performance Indicator (KPI)

| KPI | Arti | Resort Hotel | City Hotel | Total |
|---|---|---:|---:|---:|
| Total Bookings | Jumlah booking | 40.047 | 79.163 | 119.210 |
| Room Revenue (EUR) | Pendapatan kamar dari tamu yang menginap | 11.601.634 | 14.385.342 | 25.986.976 |
| Room Nights Sold | Jumlah malam kamar yang terjual | 119.824 | 134.468 | 254.292 |
| Average Daily Rate (EUR) | Pendapatan per malam kamar terjual | 96,82 | 106,98 | 102,19 |
| Cancellation Rate | Persentase booking yang batal atau tamunya tidak datang | 27,8% | 41,8% | 37,1% |
| ALOS (malam) | Rata-rata lama menginap | 4,14 | 2,92 | 3,39 |

Angka pada tabel adalah hasil dari seluruh data, bukan target. Dashboard juga menampilkan Avg Rooms Occupied, Avg Guests In House, Avg Days Booking to Cancel, dan No-Show Rate. Rumus lengkapnya ada di [measures.dax](power_bi/measures.dax).

Occupancy Rate dan RevPAR tidak dihitung karena dataset tidak memuat jumlah kamar yang tersedia.

## Visualisasi Power BI

Model data di Power BI mengikuti star schema di data warehouse.

![Model data Power BI](docs/gambar/model_power_bi.png)

### Halaman 1 - Ringkasan Booking & Pendapatan

![Dashboard ringkasan booking dan pendapatan](docs/gambar/dashboard_1_ringkasan.png)

- **V1. Pendapatan Kamar & ADR per Bulan.** Pendapatan tertinggi terjadi pada Agustus 2017 (EUR 1,97 juta, ADR 162,36) dan terendah pada Januari 2016 (EUR 0,26 juta). Pendapatan dan tarif naik di musim panas lalu turun di musim dingin.
- **V2. Cancellation Rate per Segmen Pasar.** Segmen Groups paling sering batal (61,1%), sedangkan Direct hanya 15,4%. Segmen Undefined mencapai 100%, tetapi isinya hanya 2 booking.
- **V3. Total Booking per Channel Distribusi.** Sebanyak 82% booking datang lewat agen perjalanan dan tour operator (TA/TO).

Halaman ini punya filter hotel dan tahun.

### Halaman 2 - Operasional & Siklus Booking

![Dashboard operasional dan siklus booking](docs/gambar/dashboard_2_operasional.png)

- **V4. Rata-rata Kamar Terisi per Hari.** Hunian kedua hotel turun di musim dingin. Pada Agustus 2017, City Hotel rata-rata mengisi 218 kamar per hari dan Resort Hotel 181 kamar.
- **V5. Top 10 Negara Asal Tamu.** Portugal memimpin dengan sekitar 53 ribu malam kamar, disusul United Kingdom 48 ribu dan France 29 ribu.
- **V6. Room Revenue per Tahun berdasarkan Tier Agen.** Porsi pendapatan dari agen Platinum naik dari 41,1% pada 2016 menjadi 59,1% pada 2017. Label N/A berarti booking tanpa agen.
- **V7. Rata-rata Hari dari Booking sampai Batal.** Segmen Groups rata-rata baru batal 92 hari setelah booking, sedangkan Online TA 37 hari.

## Temuan utama

- Pendapatan dan hunian selalu jatuh di sekitar pergantian tahun, dengan titik terendah di bulan Januari (264.521 pada 2016 dan 511.768 pada 2017). Puncaknya selalu bulan Agustus.
- Portugal paling banyak memesan (48.483 booking) dan paling banyak malam kamarnya (52.554), tetapi 56,7% bookingnya batal.
- Tamu United Kingdom hanya 12.120 booking, tetapi menginap rata-rata 4,97 malam sehingga malam kamarnya hampir menyamai Portugal.
- Segmen Groups paling sering batal (61,1%), sedangkan Direct hanya 15,4%.

Analisis lengkap setiap visual ada di bab 8 laporan.

## Cara menjalankan

1. **Bangun database.** Jalankan perintah ini dari folder utama repositori. Hasilnya `hotel_oltp` dan `hotel_dw` yang sudah terisi. Kalau salah satunya sudah ada, skrip berhenti tanpa menimpa data.

   ```
   psql -U postgres -f data/setup_database.sql
   ```

2. **Jalankan ETL Pentaho.** Buka `etl_pentaho/Job_ETL_Hotel.kjb` di Spoon, tekan F9, lalu klik Run. Biarkan `TGL_EFEKTIF` kosong kalau data warehouse sudah terisi dari langkah 1.

   Untuk mencoba dari data warehouse kosong, jalankan `bash etl_pentaho/siapkan_db_uji.sh`, lalu isi parameter `OLTP_DB` dengan `hotel_oltp_uji` dan `DW_DB` dengan `hotel_dw_pdi` saat Run. Isi juga `TGL_EFEKTIF` dengan `1900-01-01`, karena versi pertama agen harus berlaku sebelum booking paling lama. Kalau dibiarkan kosong, job berhenti di P4.

3. **Buka dashboard.** Buka `power_bi/Dashboard_Hotel_Kelompok2.pbix`, lalu klik Refresh kalau datanya berubah.

Koneksi diatur ke `localhost:5432` dengan user `postgres` tanpa password. Kalau PostgreSQL memakai password, isi di koneksi Pentaho dan di `CREATE USER MAPPING` pada `data/data_warehouse/03_dw_ddl.sql`. Jangan commit password tersebut.

## Struktur folder

```text
data/
  raw/                   dataset hotels.csv
  oltp/                  SQL database hotel_oltp
  data_warehouse/        SQL star schema hotel_dw dan ETL versi SQL
  setup_database.sql     membangun kedua database dari nol
etl_pentaho/
  Job_ETL_Hotel.kjb
  P1_extract_dan_dimensi_umum.ktr
  P2_dim_country.ktr
  P3_dim_agent.ktr
  P4_fact_booking.ktr
  P5_fact_daily_occupancy.ktr
  P6_fact_booking_lifecycle.ktr
  siapkan_db_uji.sh
power_bi/                dashboard .pbix dan measure DAX
docs/
  laporan/               laporan PDF
  presentasi/            slide PowerPoint
  gambar/                screenshot dan diagram
scripts/                 skrip Python pembantu
```

## Laporan dan presentasi

- [Laporan Final Project](docs/laporan/Kelompok2_Laporan_Final_Project.pdf): dokumentasi lengkap beserta analisis setiap visual
- [Laporan 1 - Langkah Pengerjaan](docs/laporan/Kelompok2_Laporan1_Langkah_Pengerjaan.pdf)
- [Laporan 2 - Struktur Database](docs/laporan/Kelompok2_Laporan2_Struktur_Database.pdf)
- [Proyek di LinkedIn](https://www.linkedin.com/in/moch-adam-arsyad-faizin-977566327/details/projects/)
- [Slide presentasi](docs/presentasi/Kelompok2_Presentasi_Hotel_BI.pptx)
