-- =====================================================================
-- 02_oltp_load.sql  |  Memuat hotels.csv ke database hotel_oltp
-- Jalankan lewat PSQL Tool (butuh perintah \copy dan \i):
--     \cd 'C:/lokasi/folder/repositori'
--     \i data/oltp/02_oltp_load.sql
-- =====================================================================
\encoding UTF8

-- 1) Tabel mentah: semua kolom teks, persis seperti CSV
DROP TABLE IF EXISTS raw_hotel_booking;
CREATE TABLE raw_hotel_booking (
    hotel TEXT, is_canceled TEXT, lead_time TEXT, arrival_date_year TEXT,
    arrival_date_month TEXT, arrival_date_week_number TEXT, arrival_date_day_of_month TEXT,
    stays_in_weekend_nights TEXT, stays_in_week_nights TEXT, adults TEXT, children TEXT,
    babies TEXT, meal TEXT, country TEXT, market_segment TEXT, distribution_channel TEXT,
    is_repeated_guest TEXT, previous_cancellations TEXT, previous_bookings_not_canceled TEXT,
    reserved_room_type TEXT, assigned_room_type TEXT, booking_changes TEXT, deposit_type TEXT,
    agent TEXT, company TEXT, days_in_waiting_list TEXT, customer_type TEXT, adr TEXT,
    required_car_parking_spaces TEXT, total_of_special_requests TEXT,
    reservation_status TEXT, reservation_status_date TEXT
);
\copy raw_hotel_booking FROM 'data/raw/hotels.csv' WITH (FORMAT csv, HEADER true)

-- 2) Data master
INSERT INTO hotel VALUES
    (1, 'Resort Hotel', 'Resort', 'Algarve'),
    (2, 'City Hotel',   'City',   'Lisbon');

\i data/oltp/00_seed_country.sql

INSERT INTO meal_plan VALUES
    ('BB', 'Bed & Breakfast'),
    ('HB', 'Half Board (sarapan + 1 makan)'),
    ('FB', 'Full Board (3 kali makan)'),
    ('SC', 'Self Catering / tanpa paket makan');

INSERT INTO room_type (room_type_code, description)
SELECT DISTINCT r, 'Tipe kamar ' || r
FROM raw_hotel_booking, LATERAL (VALUES (reserved_room_type), (assigned_room_type)) v(r)
ORDER BY 1;

INSERT INTO market_segment (segment_name)
SELECT DISTINCT market_segment FROM raw_hotel_booking ORDER BY 1;
INSERT INTO distribution_channel (channel_name)
SELECT DISTINCT distribution_channel FROM raw_hotel_booking ORDER BY 1;
INSERT INTO deposit_type (deposit_name)
SELECT DISTINCT deposit_type FROM raw_hotel_booking ORDER BY 1;
INSERT INTO customer_type (customer_type_name)
SELECT DISTINCT customer_type FROM raw_hotel_booking ORDER BY 1;

-- Agen baru semuanya mulai dari tier Bronze
INSERT INTO agent (agent_id, agent_name, agent_tier)
SELECT DISTINCT agent::int, 'Agent ' || agent, 'Bronze'
FROM raw_hotel_booking WHERE agent <> 'NULL' ORDER BY 1;

INSERT INTO company (company_id, company_name)
SELECT DISTINCT company::int, 'Company ' || company
FROM raw_hotel_booking WHERE company <> 'NULL' ORDER BY 1;

-- 3) Transaksi booking + pembersihan data
INSERT INTO booking (
    hotel_id, booking_date, arrival_date, lead_time, stays_weekend_nights, stays_week_nights,
    adults, children, babies, meal_code, country_code, segment_id, channel_id,
    is_repeated_guest, previous_cancellations, previous_bookings_not_canceled,
    reserved_room_type, assigned_room_type, booking_changes, deposit_type_id, agent_id,
    company_id, days_in_waiting_list, customer_type_id, adr, required_car_parking_spaces,
    total_of_special_requests, reservation_status, reservation_status_date)
SELECT
    h.hotel_id,
    t.arrival - r.lead_time::int,
    t.arrival,
    r.lead_time::int,
    r.stays_in_weekend_nights::smallint,
    r.stays_in_week_nights::smallint,
    r.adults::smallint,
    CASE WHEN r.children = 'NA' THEN 0 ELSE r.children::smallint END,      -- NA -> 0
    r.babies::smallint,
    CASE WHEN r.meal = 'Undefined' THEN 'SC' ELSE r.meal END,              -- Undefined = SC
    CASE WHEN r.country = 'NULL' THEN 'UNK'                                 -- NULL -> UNK
         WHEN r.country = 'CN'   THEN 'CHN' ELSE r.country END,             -- CN -> CHN
    ms.segment_id,
    dc.channel_id,
    r.is_repeated_guest = '1',
    r.previous_cancellations::smallint,
    r.previous_bookings_not_canceled::smallint,
    r.reserved_room_type,
    r.assigned_room_type,
    r.booking_changes::smallint,
    dt.deposit_type_id,
    NULLIF(r.agent, 'NULL')::int,
    NULLIF(r.company, 'NULL')::int,
    r.days_in_waiting_list::smallint,
    ct.customer_type_id,
    GREATEST(r.adr::numeric, 0),                                            -- ADR negatif -> 0
    r.required_car_parking_spaces::smallint,
    r.total_of_special_requests::smallint,
    r.reservation_status,
    r.reservation_status_date::date
FROM raw_hotel_booking r
CROSS JOIN LATERAL (SELECT make_date(r.arrival_date_year::int,
                           EXTRACT(MONTH FROM to_date(r.arrival_date_month, 'Month'))::int,
                           r.arrival_date_day_of_month::int) AS arrival) t
JOIN hotel h                 ON h.hotel_name = r.hotel
JOIN market_segment ms       ON ms.segment_name = r.market_segment
JOIN distribution_channel dc ON dc.channel_name = r.distribution_channel
JOIN deposit_type dt         ON dt.deposit_name = r.deposit_type
JOIN customer_type ct        ON ct.customer_type_name = r.customer_type
-- booking tanpa tamu sama sekali dianggap data tidak valid
WHERE r.adults::int + CASE WHEN r.children = 'NA' THEN 0 ELSE r.children::int END + r.babies::int > 0;

-- 4) Ringkasan hasil pemuatan
SELECT 'raw_hotel_booking' AS tabel, COUNT(*) AS jumlah FROM raw_hotel_booking
UNION ALL SELECT 'booking', COUNT(*) FROM booking
UNION ALL SELECT 'hotel', COUNT(*) FROM hotel
UNION ALL SELECT 'country', COUNT(*) FROM country
UNION ALL SELECT 'agent', COUNT(*) FROM agent
UNION ALL SELECT 'company', COUNT(*) FROM company
UNION ALL SELECT 'room_type', COUNT(*) FROM room_type
UNION ALL SELECT 'market_segment', COUNT(*) FROM market_segment
UNION ALL SELECT 'distribution_channel', COUNT(*) FROM distribution_channel;
