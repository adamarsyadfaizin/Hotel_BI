-- =====================================================================
-- 05_oltp_agent_tier.sql  |  Jalankan di database hotel_oltp
-- Proses bisnis tahunan: tier agen dievaluasi dari jumlah booking
-- (berdasarkan tanggal kedatangan) pada satu tahun.
--   >= 1000 booking : Platinum
--   >=  300 booking : Gold
--   >=   50 booking : Silver
--   lainnya         : Bronze
-- Perubahan tier ini nanti dicatat sebagai SCD Type 2 di dw.dim_agent.
-- =====================================================================
CREATE OR REPLACE PROCEDURE update_agent_tier(p_year INT)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE agent a
    SET agent_tier = v.tier, updated_at = now()
    FROM (
        SELECT ag.agent_id,
               CASE WHEN COUNT(b.booking_id) >= 1000 THEN 'Platinum'
                    WHEN COUNT(b.booking_id) >= 300  THEN 'Gold'
                    WHEN COUNT(b.booking_id) >= 50   THEN 'Silver'
                    ELSE 'Bronze' END AS tier
        FROM agent ag
        LEFT JOIN booking b ON b.agent_id = ag.agent_id
                           AND EXTRACT(YEAR FROM b.arrival_date) = p_year
        GROUP BY ag.agent_id
    ) v
    WHERE a.agent_id = v.agent_id AND a.agent_tier <> v.tier;
END $$;
