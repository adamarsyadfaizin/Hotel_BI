-- Cek masalah kualitas data pada tabel mentah dan cara penanganannya
SELECT 'children = NA'           AS masalah, COUNT(*) AS jumlah, 'diisi 0'            AS penanganan FROM raw_hotel_booking WHERE children = 'NA'
UNION ALL SELECT 'country = NULL', COUNT(*), 'diisi UNK (Unknown)' FROM raw_hotel_booking WHERE country = 'NULL'
UNION ALL SELECT 'country = CN',   COUNT(*), 'diganti CHN'         FROM raw_hotel_booking WHERE country = 'CN'
UNION ALL SELECT 'meal = Undefined', COUNT(*), 'digabung ke SC'    FROM raw_hotel_booking WHERE meal = 'Undefined'
UNION ALL SELECT 'adr negatif',    COUNT(*), 'dijadikan 0'         FROM raw_hotel_booking WHERE adr::numeric < 0
UNION ALL SELECT 'tanpa tamu (adults+children+babies=0)', COUNT(*), 'dibuang'
          FROM raw_hotel_booking
          WHERE adults::int + CASE WHEN children = 'NA' THEN 0 ELSE children::int END + babies::int = 0
UNION ALL SELECT 'agent = NULL',   COUNT(*), 'FK agent_id NULL'    FROM raw_hotel_booking WHERE agent = 'NULL'
UNION ALL SELECT 'company = NULL', COUNT(*), 'FK company_id NULL'  FROM raw_hotel_booking WHERE company = 'NULL';
