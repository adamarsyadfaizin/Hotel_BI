-- =====================================================================
-- setup_database.sql  |  Membangun hotel_oltp dan hotel_dw dari nol
-- Jalankan dari folder utama repositori:
--     psql -U postgres -f data/setup_database.sql
-- Kalau hotel_oltp atau hotel_dw sudah ada, skrip berhenti dan tidak menimpa apa pun.
-- =====================================================================
\set ON_ERROR_STOP on
\encoding UTF8

-- 1) Database OLTP
CREATE DATABASE hotel_oltp;
CREATE DATABASE hotel_dw;
\c hotel_oltp
\i data/oltp/01_oltp_ddl.sql
\i data/oltp/02_oltp_load.sql
\i data/oltp/05_oltp_agent_tier.sql

-- 2) Data warehouse dan ETL versi SQL
\c hotel_dw
\i data/data_warehouse/03_dw_ddl.sql
\i data/data_warehouse/04_etl_procedures.sql
CALL dw.etl_extract_booking();
CALL dw.etl_dim_umum();
CALL dw.etl_dim_country();
CALL dw.etl_dim_agent('1900-01-01');      -- versi awal: semua agen Bronze

-- 3) Simulasi SCD Type 2: tier agen dievaluasi tiap akhir tahun
\c hotel_oltp
CALL update_agent_tier(2015);
\c hotel_dw
CALL dw.etl_dim_agent('2016-01-01');
\c hotel_oltp
CALL update_agent_tier(2016);
-- Simulasi SCD Type 1 (nama) dan Type 0 (benua)
UPDATE country SET country_name = 'Türkiye', continent = 'Europe' WHERE country_code = 'TUR';
\c hotel_dw
CALL dw.etl_dim_agent('2017-01-01');
CALL dw.etl_dim_country();

-- 4) Tabel fakta
CALL dw.etl_fact_booking();
CALL dw.etl_fact_daily_occupancy();
CALL dw.etl_fact_booking_lifecycle();

SELECT 'fact_booking' AS tabel, COUNT(*) AS jumlah FROM dw.fact_booking
UNION ALL SELECT 'fact_daily_occupancy', COUNT(*) FROM dw.fact_daily_occupancy
UNION ALL SELECT 'fact_booking_lifecycle', COUNT(*) FROM dw.fact_booking_lifecycle
UNION ALL SELECT 'dim_agent', COUNT(*) FROM dw.dim_agent;
