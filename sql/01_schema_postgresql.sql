-- ============================================================
-- 01. Star Schema DDL (PostgreSQL 15+ compatible)
-- Project: Baltijos Prekyba — Retail Sales & Inventory Analytics
-- ============================================================

CREATE TABLE IF NOT EXISTS dim_stores (
    store_id        VARCHAR(16) PRIMARY KEY,
    store_name      VARCHAR(100) NOT NULL,
    city            VARCHAR(60)  NOT NULL,
    region          VARCHAR(60)  NOT NULL,
    store_size_sqm  INTEGER      NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_products (
    product_id      VARCHAR(16) PRIMARY KEY,
    product_name    VARCHAR(120) NOT NULL,
    category        VARCHAR(80)  NOT NULL,
    unit_price      NUMERIC(10,2) NOT NULL,
    unit_cost       NUMERIC(10,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_sales (
    transaction_id  VARCHAR(24) PRIMARY KEY,
    sale_date       DATE          NOT NULL,
    year_month      CHAR(7)       NOT NULL,
    year            INTEGER       NOT NULL,
    store_id        VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    product_id      VARCHAR(16)   NOT NULL REFERENCES dim_products(product_id),
    customer_id     VARCHAR(24)   NOT NULL,
    channel         VARCHAR(30)   NOT NULL,
    quantity        INTEGER       NOT NULL CHECK (quantity > 0),
    unit_price      NUMERIC(10,2) NOT NULL,
    unit_cost       NUMERIC(10,2) NOT NULL,
    discount_pct    INTEGER       NOT NULL CHECK (discount_pct BETWEEN 0 AND 100),
    gross_revenue   NUMERIC(12,2) NOT NULL,
    net_revenue     NUMERIC(12,2) NOT NULL,
    cogs            NUMERIC(12,2) NOT NULL,
    gross_profit    NUMERIC(12,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_stockouts (
    stockout_date           DATE          NOT NULL,
    store_id                VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    product_id              VARCHAR(16)   NOT NULL REFERENCES dim_products(product_id),
    is_weekend              SMALLINT      NOT NULL,
    estimated_lost_units    INTEGER       NOT NULL,
    estimated_lost_revenue  NUMERIC(12,2) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fact_sales_date_store ON fact_sales (sale_date, store_id);
CREATE INDEX IF NOT EXISTS idx_fact_sales_product    ON fact_sales (product_id);
CREATE INDEX IF NOT EXISTS idx_fact_stockouts_store  ON fact_stockouts (store_id, stockout_date);
