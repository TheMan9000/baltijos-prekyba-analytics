-- ============================================================
-- 04. Pareto 80/20 Product Revenue & Weekend Stockout Loss Analysis
-- ============================================================

-- 4A. Pareto 80/20 cumulative revenue share by SKU
WITH sku_rev AS (
    SELECT
        p.product_id,
        p.product_name,
        p.category,
        ROUND(SUM(f.net_revenue), 2) AS net_revenue,
        ROUND(SUM(f.gross_profit), 2) AS gross_profit
    FROM fact_sales f
    JOIN dim_products p ON p.product_id = f.product_id
    GROUP BY p.product_id, p.product_name, p.category
),
ranked AS (
    SELECT
        *,
        ROUND(
            100.0 * SUM(net_revenue) OVER (ORDER BY net_revenue DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            / SUM(net_revenue) OVER (),
            2
        ) AS cumulative_rev_pct
    FROM sku_rev
)
SELECT *
FROM ranked
ORDER BY net_revenue DESC
LIMIT 15;

-- 4B. Estimated lost revenue from stockouts by Store & Weekend share
SELECT
    s.city,
    s.store_name,
    COUNT(*) AS stockout_events,
    SUM(st.is_weekend) AS weekend_events,
    ROUND(100.0 * SUM(st.is_weekend) / COUNT(*), 1) AS weekend_share_pct,
    SUM(st.estimated_lost_units) AS est_lost_units,
    ROUND(SUM(st.estimated_lost_revenue), 2) AS est_lost_revenue
FROM fact_stockouts st
JOIN dim_stores s ON s.store_id = st.store_id
GROUP BY s.city, s.store_name
ORDER BY est_lost_revenue DESC;
