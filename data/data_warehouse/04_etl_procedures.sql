-- =====================================================================
-- 04_etl_procedures.sql  |  Paket ETL (stored procedure PL/pgSQL) di hotel_dw
--
--   Paket 0  dw.etl_extract_booking()          Extract booking OLTP -> stg.booking
--   Paket 1  dw.etl_dim_umum()                 dim_date, dim_hotel, dim_room_type,
--                                              dim_market_segment, dim_distribution_channel,
--                                              dim_booking_profile
--   Paket 2  dw.etl_dim_country()              SCD Type 0 + Type 1
--   Paket 3  dw.etl_dim_agent(tanggal_efektif) SCD Type 2 (+ Type 1 untuk nama)
--   Paket 4  dw.etl_fact_booking()             fact transactional
--   Paket 5  dw.etl_fact_daily_occupancy()     fact periodic snapshot
--   Paket 6  dw.etl_fact_booking_lifecycle()   fact accumulating snapshot
--   Orkestrasi: CALL dw.run_etl();
-- =====================================================================

-- ---------------------------------------------------------------------
-- Paket 0: Extract + transform booking ke staging
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_extract_booking()
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_rows  INT;
BEGIN
    TRUNCATE stg.booking;
    INSERT INTO stg.booking
    SELECT b.booking_id, b.hotel_id, b.booking_date, b.arrival_date,
           b.arrival_date + (b.stays_weekend_nights + b.stays_week_nights),   -- departure_date
           b.lead_time, b.stays_weekend_nights, b.stays_week_nights,
           b.stays_weekend_nights + b.stays_week_nights,                       -- total_nights
           b.adults, b.children, b.babies,
           b.adults + b.children + b.babies,                                   -- total_guests
           b.meal_code, b.country_code, b.segment_id, b.channel_id, b.is_repeated_guest,
           b.reserved_room_type, b.assigned_room_type, b.booking_changes, b.deposit_type_id,
           b.agent_id, b.days_in_waiting_list, b.customer_type_id, b.adr,
           b.required_car_parking_spaces, b.total_of_special_requests,
           b.reservation_status, b.reservation_status_date
    FROM src.booking b;
    GET DIAGNOSTICS v_rows = ROW_COUNT;

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, note)
    VALUES ('P0 extract_booking', v_start, clock_timestamp(), v_rows, 'OLTP -> stg.booking');
END $$;

-- ---------------------------------------------------------------------
-- Paket 1: dimensi umum
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_dim_umum()
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_ins INT := 0; v_upd INT := 0; n INT;
BEGIN
    -- dim_date: kalender 2013-2017 (mencakup tanggal booking s.d. tanggal status)
    INSERT INTO dw.dim_date
    SELECT to_char(d, 'YYYYMMDD')::int, d, EXTRACT(DAY FROM d), to_char(d, 'FMDay'),
           EXTRACT(ISODOW FROM d), EXTRACT(ISODOW FROM d) IN (6, 7), EXTRACT(WEEK FROM d),
           EXTRACT(MONTH FROM d), to_char(d, 'FMMonth'), to_char(d, 'Mon'),
           to_char(d, 'YYYY-MM'), 'Q' || EXTRACT(QUARTER FROM d), EXTRACT(YEAR FROM d)
    FROM generate_series(DATE '2013-01-01', DATE '2017-12-31', INTERVAL '1 day') AS g(d)
    ON CONFLICT (date_key) DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    -- dim_hotel: hotel_name SCD Type 1, hotel_type & location SCD Type 0
    INSERT INTO dw.dim_hotel (hotel_id, hotel_name, hotel_type, location)
    SELECT hotel_id, hotel_name, hotel_type, location FROM src.hotel
    ON CONFLICT (hotel_id) DO UPDATE
        SET hotel_name = EXCLUDED.hotel_name, updated_at = now()
        WHERE dw.dim_hotel.hotel_name <> EXCLUDED.hotel_name;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    INSERT INTO dw.dim_room_type (room_type_code, description)
    SELECT room_type_code, description FROM src.room_type
    ON CONFLICT (room_type_code) DO UPDATE SET description = EXCLUDED.description
        WHERE dw.dim_room_type.description <> EXCLUDED.description;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    INSERT INTO dw.dim_market_segment (segment_id, segment_name)
    SELECT segment_id, segment_name FROM src.market_segment
    ON CONFLICT (segment_id) DO UPDATE SET segment_name = EXCLUDED.segment_name
        WHERE dw.dim_market_segment.segment_name <> EXCLUDED.segment_name;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    INSERT INTO dw.dim_distribution_channel (channel_id, channel_name)
    SELECT channel_id, channel_name FROM src.distribution_channel
    ON CONFLICT (channel_id) DO UPDATE SET channel_name = EXCLUDED.channel_name
        WHERE dw.dim_distribution_channel.channel_name <> EXCLUDED.channel_name;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    -- dim_booking_profile (junk dimension): kombinasi yang muncul di staging
    INSERT INTO dw.dim_booking_profile (meal_code, meal_name, deposit_type, customer_type, guest_status)
    SELECT DISTINCT b.meal_code, m.meal_name, d.deposit_name, c.customer_type_name,
           CASE WHEN b.is_repeated_guest THEN 'Repeat' ELSE 'New' END
    FROM stg.booking b
    JOIN src.meal_plan m      ON m.meal_code = b.meal_code
    JOIN src.deposit_type d   ON d.deposit_type_id = b.deposit_type_id
    JOIN src.customer_type c  ON c.customer_type_id = b.customer_type_id
    ON CONFLICT (meal_code, deposit_type, customer_type, guest_status) DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, note)
    VALUES ('P1 dim_umum', v_start, clock_timestamp(), v_ins, 'date, hotel, room, segment, channel, profile');
END $$;

-- ---------------------------------------------------------------------
-- Paket 2: dim_country (SCD Type 0 + Type 1)
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_dim_country()
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_ins INT; v_upd INT;
BEGIN
    TRUNCATE stg.country;
    INSERT INTO stg.country SELECT country_code, country_name, continent FROM src.country;

    -- negara baru
    INSERT INTO dw.dim_country (country_code, country_name, continent)
    SELECT s.country_code, s.country_name, s.continent
    FROM stg.country s
    WHERE NOT EXISTS (SELECT 1 FROM dw.dim_country d WHERE d.country_code = s.country_code);
    GET DIAGNOSTICS v_ins = ROW_COUNT;

    -- SCD Type 1: nama negara ditimpa, tanpa riwayat
    UPDATE dw.dim_country d
    SET country_name = s.country_name, updated_at = now()
    FROM stg.country s
    WHERE d.country_code = s.country_code AND d.country_name <> s.country_name;
    GET DIAGNOSTICS v_upd = ROW_COUNT;

    -- SCD Type 0: continent dan country_code tidak pernah diubah walau sumber berubah

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, rows_updated, note)
    VALUES ('P2 dim_country', v_start, clock_timestamp(), v_ins, v_upd, 'SCD0 continent, SCD1 country_name');
END $$;

-- ---------------------------------------------------------------------
-- Paket 3: dim_agent (SCD Type 2 untuk agent_tier, Type 1 untuk agent_name)
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_dim_agent(p_effective_date DATE DEFAULT CURRENT_DATE)
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_ins INT := 0; v_upd INT := 0; n INT;
BEGIN
    TRUNCATE stg.agent;
    INSERT INTO stg.agent SELECT agent_id, agent_name, agent_tier FROM src.agent;

    -- baris khusus untuk booking tanpa agen
    INSERT INTO dw.dim_agent (agent_id, agent_name, agent_tier, valid_from)
    SELECT 0, 'No Agent', 'N/A', DATE '1900-01-01'
    WHERE NOT EXISTS (SELECT 1 FROM dw.dim_agent WHERE agent_id = 0);

    -- SCD Type 1: nama agen ditimpa pada semua versi
    UPDATE dw.dim_agent d SET agent_name = s.agent_name
    FROM stg.agent s
    WHERE d.agent_id = s.agent_id AND d.agent_name <> s.agent_name;
    GET DIAGNOSTICS n = ROW_COUNT; v_upd := v_upd + n;

    -- SCD Type 2 langkah 1: tutup versi lama yang tier-nya berubah
    UPDATE dw.dim_agent d
    SET valid_to = p_effective_date - 1, is_current = FALSE
    FROM stg.agent s
    WHERE d.agent_id = s.agent_id AND d.is_current AND d.agent_tier <> s.agent_tier;
    GET DIAGNOSTICS n = ROW_COUNT; v_upd := v_upd + n;

    -- SCD Type 2 langkah 2: sisipkan versi baru (agen berubah) dan agen baru
    INSERT INTO dw.dim_agent (agent_id, agent_name, agent_tier, valid_from)
    SELECT s.agent_id, s.agent_name, s.agent_tier, p_effective_date
    FROM stg.agent s
    WHERE NOT EXISTS (SELECT 1 FROM dw.dim_agent d WHERE d.agent_id = s.agent_id AND d.is_current);
    GET DIAGNOSTICS n = ROW_COUNT; v_ins := v_ins + n;

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, rows_updated, note)
    VALUES ('P3 dim_agent', v_start, clock_timestamp(), v_ins, v_upd,
            'SCD2 agent_tier, efektif ' || p_effective_date);
END $$;

-- ---------------------------------------------------------------------
-- Paket 4: fact_booking (transactional, insert booking baru saja)
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_fact_booking()
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_ins INT;
BEGIN
    INSERT INTO dw.fact_booking
    SELECT b.booking_id,
           to_char(b.booking_date, 'YYYYMMDD')::int,
           to_char(b.arrival_date, 'YYYYMMDD')::int,
           h.hotel_key, c.country_key, a.agent_key, s.segment_key, ch.channel_key,
           rr.room_type_key, ra.room_type_key, p.profile_key,
           b.lead_time, b.weekend_nights, b.week_nights, b.total_nights,
           b.adults, b.children, b.babies, b.total_guests, b.adr,
           CASE WHEN b.reservation_status = 'Check-Out' THEN b.adr * b.total_nights ELSE 0 END,
           (b.reservation_status <> 'Check-Out')::int,
           (b.reserved_room_type <> b.assigned_room_type)::int,
           b.booking_changes, b.special_requests, b.parking_spaces, b.days_in_waiting_list
    FROM stg.booking b
    JOIN dw.dim_hotel h                 ON h.hotel_id = b.hotel_id
    JOIN dw.dim_country c               ON c.country_code = b.country_code
    -- lookup SCD2: versi agen yang berlaku pada tanggal booking
    JOIN dw.dim_agent a                 ON a.agent_id = COALESCE(b.agent_id, 0)
                                       AND b.booking_date BETWEEN a.valid_from AND a.valid_to
    JOIN dw.dim_market_segment s        ON s.segment_id = b.segment_id
    JOIN dw.dim_distribution_channel ch ON ch.channel_id = b.channel_id
    JOIN dw.dim_room_type rr            ON rr.room_type_code = b.reserved_room_type
    JOIN dw.dim_room_type ra            ON ra.room_type_code = b.assigned_room_type
    JOIN src.meal_plan m                ON m.meal_code = b.meal_code
    JOIN src.deposit_type dt            ON dt.deposit_type_id = b.deposit_type_id
    JOIN src.customer_type ct           ON ct.customer_type_id = b.customer_type_id
    JOIN dw.dim_booking_profile p       ON p.meal_code = b.meal_code
                                       AND p.deposit_type = dt.deposit_name
                                       AND p.customer_type = ct.customer_type_name
                                       AND p.guest_status = CASE WHEN b.is_repeated_guest THEN 'Repeat' ELSE 'New' END
    ON CONFLICT (booking_id) DO NOTHING;     -- transaksi yang sudah ada tidak diubah
    GET DIAGNOSTICS v_ins = ROW_COUNT;

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, note)
    VALUES ('P4 fact_booking', v_start, clock_timestamp(), v_ins, 'transactional fact');
END $$;

-- ---------------------------------------------------------------------
-- Paket 5: fact_daily_occupancy (periodic snapshot harian per hotel)
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_fact_daily_occupancy(p_start DATE DEFAULT NULL, p_end DATE DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_from DATE; v_to DATE; v_ins INT;
BEGIN
    SELECT COALESCE(p_start, MIN(arrival_date)), COALESCE(p_end, MAX(arrival_date))
    INTO v_from, v_to FROM stg.booking;

    -- snapshot periode yang diproses dihitung ulang
    DELETE FROM dw.fact_daily_occupancy
    WHERE date_key BETWEEN to_char(v_from, 'YYYYMMDD')::int AND to_char(v_to, 'YYYYMMDD')::int;

    WITH stay AS (            -- satu baris per malam menginap (hanya tamu yang benar-benar datang)
        SELECT b.hotel_id, g.night::date AS d, b.total_guests, b.adr
        FROM stg.booking b
        CROSS JOIN LATERAL generate_series(b.arrival_date, b.departure_date - 1, INTERVAL '1 day') g(night)
        WHERE b.reservation_status = 'Check-Out'
    ),
    occ AS (SELECT hotel_id, d, COUNT(*) AS rooms, SUM(total_guests) AS guests, SUM(adr) AS rev
            FROM stay GROUP BY 1, 2),
    arr AS (SELECT hotel_id, arrival_date AS d, COUNT(*) AS n FROM stg.booking
            WHERE reservation_status = 'Check-Out' GROUP BY 1, 2),
    dep AS (SELECT hotel_id, departure_date AS d, COUNT(*) AS n FROM stg.booking
            WHERE reservation_status = 'Check-Out' GROUP BY 1, 2),
    nb  AS (SELECT hotel_id, booking_date AS d, COUNT(*) AS n FROM stg.booking GROUP BY 1, 2),
    cxl AS (SELECT hotel_id, status_date AS d, COUNT(*) AS n FROM stg.booking
            WHERE reservation_status = 'Canceled' GROUP BY 1, 2)
    INSERT INTO dw.fact_daily_occupancy (date_key, hotel_key, rooms_occupied, guests_in_house,
           room_revenue, arrivals, departures, new_bookings, cancellations)
    SELECT dd.date_key, h.hotel_key,
           COALESCE(occ.rooms, 0), COALESCE(occ.guests, 0), COALESCE(occ.rev, 0),
           COALESCE(arr.n, 0), COALESCE(dep.n, 0), COALESCE(nb.n, 0), COALESCE(cxl.n, 0)
    FROM dw.dim_date dd
    CROSS JOIN dw.dim_hotel h
    LEFT JOIN occ ON occ.hotel_id = h.hotel_id AND occ.d = dd.full_date
    LEFT JOIN arr ON arr.hotel_id = h.hotel_id AND arr.d = dd.full_date
    LEFT JOIN dep ON dep.hotel_id = h.hotel_id AND dep.d = dd.full_date
    LEFT JOIN nb  ON nb.hotel_id  = h.hotel_id AND nb.d  = dd.full_date
    LEFT JOIN cxl ON cxl.hotel_id = h.hotel_id AND cxl.d = dd.full_date
    WHERE dd.full_date BETWEEN v_from AND v_to;
    GET DIAGNOSTICS v_ins = ROW_COUNT;

    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, note)
    VALUES ('P5 fact_daily_occupancy', v_start, clock_timestamp(), v_ins,
            'periodic snapshot ' || v_from || ' s.d. ' || v_to);
END $$;

-- ---------------------------------------------------------------------
-- Paket 6: fact_booking_lifecycle (accumulating snapshot, MERGE)
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.etl_fact_booking_lifecycle()
LANGUAGE plpgsql AS $$
DECLARE
    v_start TIMESTAMP := clock_timestamp();
    v_before INT; v_after INT; v_merged INT;
BEGIN
    SELECT COUNT(*) INTO v_before FROM dw.fact_booking_lifecycle;

    MERGE INTO dw.fact_booking_lifecycle f
    USING (
        SELECT b.booking_id, h.hotel_key, a.agent_key, s.segment_key,
               to_char(b.booking_date, 'YYYYMMDD')::int AS booking_date_key,
               to_char(b.arrival_date, 'YYYYMMDD')::int AS arrival_date_key,
               CASE WHEN b.reservation_status = 'Canceled'
                    THEN to_char(b.status_date, 'YYYYMMDD')::int END AS cancel_date_key,
               CASE WHEN b.reservation_status = 'Check-Out'
                    THEN to_char(b.arrival_date, 'YYYYMMDD')::int END AS checkin_date_key,
               CASE WHEN b.reservation_status = 'Check-Out'
                    THEN to_char(b.status_date, 'YYYYMMDD')::int END AS checkout_date_key,
               b.reservation_status AS current_status,
               b.lead_time AS days_booking_to_arrival,
               CASE WHEN b.reservation_status = 'Canceled' THEN b.status_date - b.booking_date END AS days_booking_to_cancel,
               CASE WHEN b.reservation_status = 'Canceled' THEN b.arrival_date - b.status_date END AS days_cancel_before_arrival,
               CASE WHEN b.reservation_status = 'Check-Out' THEN (b.status_date - b.arrival_date)::smallint END AS nights_stayed,
               (b.reservation_status = 'Canceled')::int AS is_canceled,
               (b.reservation_status = 'No-Show')::int AS is_no_show,
               (b.reservation_status = 'Check-Out')::int AS is_completed
        FROM stg.booking b
        JOIN dw.dim_hotel h          ON h.hotel_id = b.hotel_id
        JOIN dw.dim_agent a          ON a.agent_id = COALESCE(b.agent_id, 0)
                                    AND b.booking_date BETWEEN a.valid_from AND a.valid_to
        JOIN dw.dim_market_segment s ON s.segment_id = b.segment_id
    ) x ON f.booking_id = x.booking_id
    -- milestone baru tercapai -> baris yang sama diperbarui (ciri accumulating snapshot)
    WHEN MATCHED AND f.current_status IS DISTINCT FROM x.current_status THEN UPDATE SET
        cancel_date_key = x.cancel_date_key, checkin_date_key = x.checkin_date_key,
        checkout_date_key = x.checkout_date_key, current_status = x.current_status,
        days_booking_to_cancel = x.days_booking_to_cancel,
        days_cancel_before_arrival = x.days_cancel_before_arrival,
        nights_stayed = x.nights_stayed, is_canceled = x.is_canceled,
        is_no_show = x.is_no_show, is_completed = x.is_completed, last_updated_at = now()
    WHEN NOT MATCHED THEN INSERT (booking_id, hotel_key, agent_key, segment_key, booking_date_key,
        arrival_date_key, cancel_date_key, checkin_date_key, checkout_date_key, current_status,
        days_booking_to_arrival, days_booking_to_cancel, days_cancel_before_arrival, nights_stayed,
        is_canceled, is_no_show, is_completed)
    VALUES (x.booking_id, x.hotel_key, x.agent_key, x.segment_key, x.booking_date_key,
        x.arrival_date_key, x.cancel_date_key, x.checkin_date_key, x.checkout_date_key,
        x.current_status, x.days_booking_to_arrival, x.days_booking_to_cancel,
        x.days_cancel_before_arrival, x.nights_stayed, x.is_canceled, x.is_no_show, x.is_completed);
    GET DIAGNOSTICS v_merged = ROW_COUNT;

    SELECT COUNT(*) INTO v_after FROM dw.fact_booking_lifecycle;
    INSERT INTO dw.etl_log (package_name, started_at, finished_at, rows_inserted, rows_updated, note)
    VALUES ('P6 fact_booking_lifecycle', v_start, clock_timestamp(), v_after - v_before,
            v_merged - (v_after - v_before), 'accumulating snapshot (MERGE)');
END $$;

-- ---------------------------------------------------------------------
-- Orkestrasi seluruh paket
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE dw.run_etl(p_effective_date DATE DEFAULT CURRENT_DATE)
LANGUAGE plpgsql AS $$
BEGIN
    CALL dw.etl_extract_booking();
    CALL dw.etl_dim_umum();
    CALL dw.etl_dim_country();
    CALL dw.etl_dim_agent(p_effective_date);
    CALL dw.etl_fact_booking();
    CALL dw.etl_fact_daily_occupancy();
    CALL dw.etl_fact_booking_lifecycle();
END $$;
