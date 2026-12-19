-- =====================================================================
-- 03_dw_ddl.sql  |  Database data warehouse: hotel_dw
-- Skema:
--   src : foreign table ke hotel_oltp (postgres_fdw) -> tahap Extract
--   stg : tabel staging -> tahap Transform
--   dw  : star schema (dimensi + 3 jenis fact table) -> tahap Load
-- Jalankan di Query Tool pada database hotel_dw.
-- =====================================================================

-- ---------- Koneksi ke OLTP ----------
CREATE EXTENSION IF NOT EXISTS postgres_fdw;
DROP SERVER IF EXISTS oltp_server CASCADE;
CREATE SERVER oltp_server FOREIGN DATA WRAPPER postgres_fdw
    OPTIONS (host 'localhost', port '5432', dbname 'hotel_oltp');
CREATE USER MAPPING FOR CURRENT_USER SERVER oltp_server OPTIONS (user 'postgres');

DROP SCHEMA IF EXISTS src CASCADE;
DROP SCHEMA IF EXISTS stg CASCADE;
DROP SCHEMA IF EXISTS dw  CASCADE;
CREATE SCHEMA src;
CREATE SCHEMA stg;
CREATE SCHEMA dw;

IMPORT FOREIGN SCHEMA public EXCEPT (raw_hotel_booking)
    FROM SERVER oltp_server INTO src;

-- ---------- Staging ----------
CREATE TABLE stg.booking (
    booking_id INT PRIMARY KEY, hotel_id SMALLINT, booking_date DATE, arrival_date DATE,
    departure_date DATE, lead_time INT, weekend_nights SMALLINT, week_nights SMALLINT,
    total_nights SMALLINT, adults SMALLINT, children SMALLINT, babies SMALLINT,
    total_guests SMALLINT, meal_code VARCHAR(10), country_code CHAR(3), segment_id SMALLINT,
    channel_id SMALLINT, is_repeated_guest BOOLEAN, reserved_room_type CHAR(1),
    assigned_room_type CHAR(1), booking_changes SMALLINT, deposit_type_id SMALLINT,
    agent_id INT, days_in_waiting_list SMALLINT, customer_type_id SMALLINT,
    adr NUMERIC(8,2), parking_spaces SMALLINT, special_requests SMALLINT,
    reservation_status VARCHAR(10), status_date DATE
);

CREATE TABLE stg.country (country_code CHAR(3), country_name VARCHAR(60), continent VARCHAR(20));
CREATE TABLE stg.agent   (agent_id INT, agent_name VARCHAR(30), agent_tier VARCHAR(10));

-- ---------- Log ETL ----------
CREATE TABLE dw.etl_log (
    log_id        SERIAL PRIMARY KEY,
    package_name  VARCHAR(40) NOT NULL,
    started_at    TIMESTAMP NOT NULL,
    finished_at   TIMESTAMP,
    rows_inserted INT DEFAULT 0,
    rows_updated  INT DEFAULT 0,
    note          TEXT
);

-- ---------- Dimensi ----------
CREATE TABLE dw.dim_date (
    date_key      INT PRIMARY KEY,                  -- format YYYYMMDD
    full_date     DATE NOT NULL UNIQUE,
    day_of_month  SMALLINT NOT NULL,
    day_name      VARCHAR(10) NOT NULL,
    day_of_week   SMALLINT NOT NULL,                -- 1 = Senin ... 7 = Minggu
    is_weekend    BOOLEAN NOT NULL,
    week_of_year  SMALLINT NOT NULL,
    month_num     SMALLINT NOT NULL,
    month_name    VARCHAR(10) NOT NULL,
    month_short   CHAR(3) NOT NULL,
    year_month    CHAR(7) NOT NULL,                 -- 2016-08
    quarter       CHAR(2) NOT NULL,                 -- Q1..Q4
    year          SMALLINT NOT NULL
);

CREATE TABLE dw.dim_hotel (
    hotel_key     SERIAL PRIMARY KEY,
    hotel_id      SMALLINT NOT NULL UNIQUE,         -- natural key
    hotel_name    VARCHAR(30) NOT NULL,             -- SCD Type 1
    hotel_type    VARCHAR(10) NOT NULL,             -- SCD Type 0
    location      VARCHAR(30) NOT NULL,             -- SCD Type 0
    updated_at    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE dw.dim_country (
    country_key   SERIAL PRIMARY KEY,
    country_code  CHAR(3) NOT NULL UNIQUE,          -- natural key, SCD Type 0
    country_name  VARCHAR(60) NOT NULL,             -- SCD Type 1
    continent     VARCHAR(20) NOT NULL,             -- SCD Type 0
    updated_at    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE dw.dim_agent (
    agent_key     SERIAL PRIMARY KEY,
    agent_id      INT NOT NULL,                     -- natural key (0 = tanpa agen)
    agent_name    VARCHAR(30) NOT NULL,             -- SCD Type 1
    agent_tier    VARCHAR(10) NOT NULL,             -- SCD Type 2
    valid_from    DATE NOT NULL,
    valid_to      DATE NOT NULL DEFAULT DATE '9999-12-31',
    is_current    BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (agent_id, valid_from)
);

CREATE TABLE dw.dim_room_type (
    room_type_key  SERIAL PRIMARY KEY,
    room_type_code CHAR(1) NOT NULL UNIQUE,
    description    VARCHAR(40) NOT NULL
);

CREATE TABLE dw.dim_market_segment (
    segment_key   SERIAL PRIMARY KEY,
    segment_id    SMALLINT NOT NULL UNIQUE,
    segment_name  VARCHAR(20) NOT NULL
);

CREATE TABLE dw.dim_distribution_channel (
    channel_key   SERIAL PRIMARY KEY,
    channel_id    SMALLINT NOT NULL UNIQUE,
    channel_name  VARCHAR(20) NOT NULL
);

-- Junk dimension: atribut berkardinalitas rendah dari booking
CREATE TABLE dw.dim_booking_profile (
    profile_key        SERIAL PRIMARY KEY,
    meal_code          VARCHAR(10) NOT NULL,
    meal_name          VARCHAR(40) NOT NULL,
    deposit_type       VARCHAR(20) NOT NULL,
    customer_type      VARCHAR(20) NOT NULL,
    guest_status       VARCHAR(10) NOT NULL,        -- 'Repeat' / 'New'
    UNIQUE (meal_code, deposit_type, customer_type, guest_status)
);

-- ---------- Fact 1: Transactional (1 baris = 1 booking) ----------
CREATE TABLE dw.fact_booking (
    booking_id          INT PRIMARY KEY,            -- degenerate dimension
    booking_date_key    INT NOT NULL REFERENCES dw.dim_date,
    arrival_date_key    INT NOT NULL REFERENCES dw.dim_date,
    hotel_key           INT NOT NULL REFERENCES dw.dim_hotel,
    country_key         INT NOT NULL REFERENCES dw.dim_country,
    agent_key           INT NOT NULL REFERENCES dw.dim_agent,
    segment_key         INT NOT NULL REFERENCES dw.dim_market_segment,
    channel_key         INT NOT NULL REFERENCES dw.dim_distribution_channel,
    reserved_room_key   INT NOT NULL REFERENCES dw.dim_room_type,
    assigned_room_key   INT NOT NULL REFERENCES dw.dim_room_type,
    profile_key         INT NOT NULL REFERENCES dw.dim_booking_profile,
    lead_time           INT NOT NULL,
    weekend_nights      SMALLINT NOT NULL,
    week_nights         SMALLINT NOT NULL,
    total_nights        SMALLINT NOT NULL,
    adults              SMALLINT NOT NULL,
    children            SMALLINT NOT NULL,
    babies              SMALLINT NOT NULL,
    total_guests        SMALLINT NOT NULL,
    adr                 NUMERIC(8,2) NOT NULL,
    room_revenue        NUMERIC(12,2) NOT NULL,     -- adr x malam, hanya yang Check-Out
    is_canceled         SMALLINT NOT NULL,
    is_room_changed     SMALLINT NOT NULL,          -- kamar diberikan <> kamar dipesan
    booking_changes     SMALLINT NOT NULL,
    special_requests    SMALLINT NOT NULL,
    parking_spaces      SMALLINT NOT NULL,
    days_in_waiting_list SMALLINT NOT NULL,
    loaded_at           TIMESTAMP NOT NULL DEFAULT now()
);

-- ---------- Fact 2: Periodic snapshot (1 baris = 1 hotel per hari) ----------
CREATE TABLE dw.fact_daily_occupancy (
    date_key            INT NOT NULL REFERENCES dw.dim_date,
    hotel_key           INT NOT NULL REFERENCES dw.dim_hotel,
    rooms_occupied      INT NOT NULL,               -- kamar terisi malam itu
    guests_in_house     INT NOT NULL,
    room_revenue        NUMERIC(12,2) NOT NULL,     -- jumlah ADR kamar terisi
    arrivals            INT NOT NULL,
    departures          INT NOT NULL,
    new_bookings        INT NOT NULL,               -- booking yang dibuat hari itu
    cancellations       INT NOT NULL,               -- pembatalan yang terjadi hari itu
    loaded_at           TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (date_key, hotel_key)
);

-- ---------- Fact 3: Accumulating snapshot (1 baris = siklus hidup 1 booking) ----------
CREATE TABLE dw.fact_booking_lifecycle (
    booking_id          INT PRIMARY KEY,
    hotel_key           INT NOT NULL REFERENCES dw.dim_hotel,
    agent_key           INT NOT NULL REFERENCES dw.dim_agent,
    segment_key         INT NOT NULL REFERENCES dw.dim_market_segment,
    booking_date_key    INT NOT NULL REFERENCES dw.dim_date,   -- milestone 1: dipesan
    arrival_date_key    INT NOT NULL REFERENCES dw.dim_date,   -- rencana kedatangan
    cancel_date_key     INT REFERENCES dw.dim_date,            -- milestone 2a: dibatalkan
    checkin_date_key    INT REFERENCES dw.dim_date,            -- milestone 2b: check-in
    checkout_date_key   INT REFERENCES dw.dim_date,            -- milestone 3: check-out
    current_status      VARCHAR(10) NOT NULL,
    days_booking_to_arrival INT NOT NULL,           -- lead time
    days_booking_to_cancel  INT,
    days_cancel_before_arrival INT,
    nights_stayed       SMALLINT,
    is_canceled         SMALLINT NOT NULL,
    is_no_show          SMALLINT NOT NULL,
    is_completed        SMALLINT NOT NULL,
    first_loaded_at     TIMESTAMP NOT NULL DEFAULT now(),
    last_updated_at     TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX ix_fb_arrival ON dw.fact_booking (arrival_date_key);
CREATE INDEX ix_fl_status  ON dw.fact_booking_lifecycle (current_status);
