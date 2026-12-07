# Power BI duomenų modelis ir DAX formulės

Norėdami atkurti ataskaitą **Power BI Desktop**:
1. Importuokite 4 švarius failus iš `data/clean/`:
   - `fact_sales.csv`
   - `fact_stockouts.csv`
   - `dim_stores.csv`
   - `dim_products.csv`
2. Sukurkite žvaigždės schemos (*Star Schema*) ryšius (`1:*`):
   - `dim_stores[store_id]` → `fact_sales[store_id]` ir `fact_stockouts[store_id]`
   - `dim_products[product_id]` → `fact_sales[product_id]` ir `fact_stockouts[product_id]`
3. Sukurkite kalendoriaus lentelę `dim_date` ir pridėkite žemiau esančias DAX matas (*Measures*).

```dax
-- Kalendoriaus lentelė
dim_date =
ADDCOLUMNS (
    CALENDAR ( DATE ( 2024, 1, 1 ), DATE ( 2025, 12, 31 ) ),
    "Year", YEAR ( [Date] ),
    "MonthNo", MONTH ( [Date] ),
    "YearMonth", FORMAT ( [Date], "YYYY-MM" ),
    "IsWeekend", IF ( WEEKDAY ( [Date], 2 ) >= 6, "Savaitgalis", "Darbo diena" )
)

-- Pagrindinės finansinės matos
Total Revenue = SUM ( fact_sales[net_revenue] )

Gross Profit = SUM ( fact_sales[gross_profit] )

Gross Margin % =
DIVIDE ( [Gross Profit], [Total Revenue], 0 )

Orders = DISTINCTCOUNT ( fact_sales[transaction_id] )

Average Order Value (AOV) =
DIVIDE ( [Total Revenue], [Orders], 0 )

-- Metinis augimas (YoY)
Revenue PY =
CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( dim_date[Date] ) )

Revenue YoY % =
DIVIDE ( [Total Revenue] - [Revenue PY], [Revenue PY], 0 )

-- Prekių trūkumai (Stockout analizė)
Estimated Stockout Loss = SUM ( fact_stockouts[estimated_lost_revenue] )

Weekend Stockout Share % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_stockouts ), fact_stockouts[is_weekend] = 1 ),
    COUNTROWS ( fact_stockouts ),
    0
)
```
