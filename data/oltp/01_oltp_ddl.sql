-- =====================================================================
-- 01_oltp_ddl.sql  |  Database OLTP: hotel_oltp
-- Skema transaksional (ternormalisasi, 3NF) untuk sistem reservasi hotel.
-- Jalankan di Query Tool pada database hotel_oltp.
-- =====================================================================

DROP TABLE IF EXISTS booking, agent, company, room_type, meal_plan, country, hotel,
    market_segment, distribution_channel, deposit_type, customer_type CASCADE;

-- ---------- Data master ----------
CREATE TABLE hotel (
    hotel_id      SMALLINT PRIMARY KEY,
    hotel_name    VARCHAR(30) NOT NULL UNIQUE,
    hotel_type    VARCHAR(10) NOT NULL CHECK (hotel_type IN ('Resort', 'City')),
    location      VARCHAR(30) NOT NULL          -- wilayah di Portugal (Algarve / Lisbon)
);

CREATE TABLE country (
    country_code  CHAR(3) PRIMARY KEY,          -- ISO 3166-1 alpha-3
    country_name  VARCHAR(60) NOT NULL,
    continent     VARCHAR(20) NOT NULL
);

CREATE TABLE room_type (
    room_type_code CHAR(1) PRIMARY KEY,         -- kode dianonimkan oleh sumber data
    description    VARCHAR(40) NOT NULL
);

CREATE TABLE meal_plan (
    meal_code     VARCHAR(10) PRIMARY KEY,
    meal_name     VARCHAR(40) NOT NULL
);

CREATE TABLE market_segment (
    segment_id    SMALLSERIAL PRIMARY KEY,
    segment_name  VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE distribution_channel (
    channel_id    SMALLSERIAL PRIMARY KEY,
    channel_name  VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE deposit_type (
    deposit_type_id SMALLSERIAL PRIMARY KEY,
    deposit_name    VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE customer_type (
    customer_type_id   SMALLSERIAL PRIMARY KEY,
    customer_type_name VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE agent (
    agent_id      INTEGER PRIMARY KEY,          -- ID agen dari sumber (dianonimkan)
    agent_name    VARCHAR(30) NOT NULL,
    agent_tier    VARCHAR(10) NOT NULL DEFAULT 'Bronze'
                  CHECK (agent_tier IN ('Bronze', 'Silver', 'Gold', 'Platinum')),
    updated_at    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE company (
    company_id    INTEGER PRIMARY KEY,          -- ID perusahaan dari sumber (dianonimkan)
    company_name  VARCHAR(30) NOT NULL
);

-- ---------- Transaksi ----------
CREATE TABLE booking (
    booking_id                  SERIAL PRIMARY KEY,
    hotel_id                    SMALLINT    NOT NULL REFERENCES hotel,
    booking_date                DATE        NOT NULL,   -- arrival_date - lead_time
    arrival_date                DATE        NOT NULL,
    lead_time                   INTEGER     NOT NULL CHECK (lead_time >= 0),
    stays_weekend_nights        SMALLINT    NOT NULL,
    stays_week_nights           SMALLINT    NOT NULL,
    adults                      SMALLINT    NOT NULL,
    children                    SMALLINT    NOT NULL,
    babies                      SMALLINT    NOT NULL,
    meal_code                   VARCHAR(10) NOT NULL REFERENCES meal_plan,
    country_code                CHAR(3)     NOT NULL REFERENCES country,
    segment_id                  SMALLINT    NOT NULL REFERENCES market_segment,
    channel_id                  SMALLINT    NOT NULL REFERENCES distribution_channel,
    is_repeated_guest           BOOLEAN     NOT NULL,
    previous_cancellations      SMALLINT    NOT NULL,
    previous_bookings_not_canceled SMALLINT NOT NULL,
    reserved_room_type          CHAR(1)     NOT NULL REFERENCES room_type,
    assigned_room_type          CHAR(1)     NOT NULL REFERENCES room_type,
    booking_changes             SMALLINT    NOT NULL,
    deposit_type_id             SMALLINT    NOT NULL REFERENCES deposit_type,
    agent_id                    INTEGER     REFERENCES agent,      -- NULL = tanpa agen
    company_id                  INTEGER     REFERENCES company,    -- NULL = bukan korporat
    days_in_waiting_list        SMALLINT    NOT NULL,
    customer_type_id            SMALLINT    NOT NULL REFERENCES customer_type,
    adr                         NUMERIC(8,2) NOT NULL CHECK (adr >= 0),  -- Average Daily Rate (EUR)
    required_car_parking_spaces SMALLINT    NOT NULL,
    total_of_special_requests   SMALLINT    NOT NULL,
    reservation_status          VARCHAR(10) NOT NULL
                                CHECK (reservation_status IN ('Check-Out', 'Canceled', 'No-Show')),
    reservation_status_date     DATE        NOT NULL,
    created_at                  TIMESTAMP   NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMP   NOT NULL DEFAULT now()
);

CREATE INDEX ix_booking_hotel_arrival ON booking (hotel_id, arrival_date);
CREATE INDEX ix_booking_agent ON booking (agent_id);
CREATE INDEX ix_booking_country ON booking (country_code);
