#!/usr/bin/env bash
# Menyiapkan database uji (hotel_oltp_uji, hotel_dw_pdi) agar hotel_oltp dan hotel_dw asli tidak tersentuh.
# Jalankan dari folder utama repositori:  bash etl_pentaho/siapkan_db_uji.sh
set -e
P="psql -U postgres -v ON_ERROR_STOP=1 -q"
$P -c "DROP DATABASE IF EXISTS hotel_dw_pdi" -c "DROP DATABASE IF EXISTS hotel_oltp_uji"
$P -c "CREATE DATABASE hotel_oltp_uji TEMPLATE hotel_oltp" -c "CREATE DATABASE hotel_dw_pdi"
# kondisi awal OLTP sebelum simulasi SCD
$P -d hotel_oltp_uji -c "UPDATE agent SET agent_tier='Bronze'" \
   -c "UPDATE country SET country_name='Turkey', continent='Asia' WHERE country_code='TUR'"
sed "s/dbname 'hotel_oltp'/dbname 'hotel_oltp_uji'/" data/data_warehouse/03_dw_ddl.sql | $P -d hotel_dw_pdi
echo "Database uji siap."
