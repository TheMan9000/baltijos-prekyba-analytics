-- ============================================================
-- 02. Monthly Revenue, Gross Margin % & MoM / YoY Growth (CTEs + LAG)
-- ============================================================

WITH monthly_kpis AS (
    SELECT
        year_month,
        year,
        COUNT(DISTINCT transaction_id) AS orders,
        SUM(quantity) AS units_sold,
        ROUND(SUM(net_revenue), 2) AS net_revenue,
        ROUND(SUM(gross_profit), 2) AS gross_profit,
        ROUND(100.0 * SUM(gross_profit) / NULLIF(SUM(net_revenue), 0), 2) AS gross_margin_pct,
        ROUND(SUM(net_revenue) / COUNT(DISTINCT transaction_id), 2) AS avg_order_value
    FROM fact_sales
    GROUP BY year_month, year
)
SELECT
    year_month,
    orders,
    net_revenue,
    gross_profit,
    gross_margin_pct,
    avg_order_value,
    ROUND(
        100.0 * (net_revenue - LAG(net_revenue) OVER (ORDER BY year_month))
        / NULLIF(LAG(net_revenue) OVER (ORDER BY year_month), 0),
        2
    ) AS mom_growth_pct,
    ROUND(
        100.0 * (net_revenue - LAG(net_revenue, 12) OVER (ORDER BY year_month))
        / NULLIF(LAG(net_revenue, 12) OVER (ORDER BY year_month), 0),
        2
    ) AS yoy_growth_pct
FROM monthly_kpis
ORDER BY year_month;
