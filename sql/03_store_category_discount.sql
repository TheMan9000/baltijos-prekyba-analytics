-- ============================================================
-- 03. Store Ranking, Category Profitability & Discount Erosion Analysis
-- ============================================================

-- 3A. Store performance & revenue per square meter
WITH store_perf AS (
    SELECT
        s.store_id,
        s.store_name,
        s.city,
        s.store_size_sqm,
        COUNT(DISTINCT f.transaction_id) AS orders,
        ROUND(SUM(f.net_revenue), 2) AS net_revenue,
        ROUND(SUM(f.gross_profit), 2) AS gross_profit,
        ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2) AS margin_pct,
        ROUND(SUM(f.net_revenue) / s.store_size_sqm, 2) AS revenue_per_sqm
    FROM fact_sales f
    JOIN dim_stores s ON s.store_id = f.store_id
    GROUP BY s.store_id, s.store_name, s.city, s.store_size_sqm
)
SELECT
    DENSE_RANK() OVER (ORDER BY net_revenue DESC) AS revenue_rank,
    *
FROM store_perf
ORDER BY revenue_rank;

-- 3B. Discount tier impact on Gross Margin % (identifies profit erosion)
SELECT
    CASE
        WHEN discount_pct = 0 THEN '0% (Be nuolaidos)'
        WHEN discount_pct BETWEEN 5 AND 15 THEN '5-15%'
        WHEN discount_pct = 20 THEN '20%'
        ELSE '30-35% (Didelė nuolaida)'
    END AS discount_tier,
    COUNT(*) AS orders,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(gross_profit), 2) AS gross_profit,
    ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS gross_margin_pct
FROM fact_sales
GROUP BY discount_tier
ORDER BY gross_margin_pct DESC;
