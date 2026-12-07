"""
Retail Data Generator & ETL Cleaning Pipeline
Project: Baltijos Prekyba — Retail Sales & Inventory Analytics
Author: Laurynas Staškevičius

1. Generates realistic raw multi-store Lithuanian retail data (2024–2025, ~60,000 rows)
   with realistic data quality issues (duplicates, messy whitespace, invalid dates/nulls).
2. Runs a deterministic ETL cleaning & validation step, logging exact data quality metrics.
3. Outputs star-schema clean CSVs (Power BI / PostgreSQL ready), a SQLite DB for SQL verification,
   and pre-aggregated JSON for the interactive web dashboard.
"""

import csv
import json
import random
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
CLEAN_DIR = BASE_DIR / "data" / "clean"
DASH_DATA_DIR = BASE_DIR / "dashboard" / "data"
DB_PATH = BASE_DIR / "data" / "retail_analytics.db"

for d in (RAW_DIR, CLEAN_DIR, DASH_DATA_DIR):
    d.mkdir(parents=True, exist_ok=True)

random.seed(42)

STORES = [
    {"store_id": "STR-01", "store_name": "Klaipėda Akropolis", "city": "Klaipėda", "region": "Vakarų", "store_size_sqm": 2800, "weight": 1.15},
    {"store_id": "STR-02", "store_name": "Vilnius Ozas", "city": "Vilnius", "region": "Rytų", "store_size_sqm": 3600, "weight": 1.55},
    {"store_id": "STR-03", "store_name": "Kaunas Mega", "city": "Kaunas", "region": "Vidurio", "store_size_sqm": 3100, "weight": 1.30},
    {"store_id": "STR-04", "store_name": "Šiauliai Tilžė", "city": "Šiauliai", "region": "Šiaurės", "store_size_sqm": 1900, "weight": 0.82},
    {"store_id": "STR-05", "store_name": "Panevėžys RYO", "city": "Panevėžys", "region": "Šiaurės", "store_size_sqm": 1750, "weight": 0.78},
]

CATEGORIES = [
    ("Elektronika", 120.0, 480.0, 0.24, 0.14),
    ("Buitinė technika", 85.0, 340.0, 0.28, 0.12),
    ("Namų apyvoka", 12.0, 68.0, 0.42, 0.18),
    ("Maistas ir gėrimai", 3.5, 22.0, 0.31, 0.22),
    ("Grožis ir sveikata", 9.0, 55.0, 0.46, 0.13),
    ("Sportas ir laisvalaikis", 25.0, 160.0, 0.37, 0.10),
    ("Apranga", 18.0, 95.0, 0.49, 0.11),
]

PRODUCT_TEMPLATES = {
    "Elektronika": ["Belaidės ausinės Pro", "Išmanusis laikrodis Fit", "Powerbank 20000mAh", "Bluetooth kolonėlė", "USB-C Hub 8-in-1", "Klaviatūra mechaninė", "Pelė belaidė Ergonomic", "Planšetė 10.5\""],
    "Buitinė technika": ["Kavos aparatas Espresso", "Oro gruzdintuvė 5L", "Dulkių siurblys robotas", "Elektrinis virdulys", "Trintuvas KitchenMax", "Lygintuvas garinis", "Skrebučių keptuvė"],
    "Namų apyvoka": ["Keptuvė nesvylanti 28cm", "Patalynės komplektas", "LED stalinė lempa", "Maisto dėžučių rinkinys", "Termosas 1L", "Rankšluosčių rinkinys", "Peilių komplektas 5vnt"],
    "Maistas ir gėrimai": ["Kavos pupelės Arabica 1kg", "Alyvuogių aliejus Extra Virgin", "Ekologiška žalioji arbata", "Riešutų mišinys 500g", "Medus natūralus 700g", "Baltyminis batonėlis 12vnt", "Šokoladas juodasis 85%"],
    "Grožis ir sveikata": ["Vitaminas D3+K2", "Veido kremas drėkinantis", "Elektrinis dantų šepetėlis", "Šampūnas natūralus 500ml", "Plaukų džiovintuvas Ionic", "Kūno losjonas", "Omega-3 kapsulės"],
    "Sportas ir laisvalaikis": ["Jogos kilimėlis Pro", "Hantelių rinkinys 2x5kg", "Gertuvė sportinė 750ml", "Kuprinė žygiams 30L", "Fitneso gumų rinkinys", "Šokdynė su skaitikliu"],
    "Apranga": ["Džemperis medvilninis", "Sportiniai marškinėliai DryFit", "Striukė nuo lietaus", "Kojinių rinkinys 5 poros", "Kepurė žieminė vilnonė", "Laisvalaikio kelnės"],
}

PRODUCTS = []
pid = 1001
for cat, pmin, pmax, margin, cat_weight in CATEGORIES:
    names = PRODUCT_TEMPLATES[cat]
    for name in names:
        price = round(random.uniform(pmin, pmax), 2)
        unit_cost = round(price * (1.0 - random.uniform(margin - 0.05, margin + 0.05)), 2)
        PRODUCTS.append({
            "product_id": f"SKU-{pid}",
            "product_name": name,
            "category": cat,
            "unit_price": price,
            "unit_cost": unit_cost,
            "cat_weight": cat_weight / len(names),
        })
        pid += 1

SEASONALITY = {
    1: 0.82, 2: 0.85, 3: 0.94, 4: 0.97, 5: 1.02, 6: 1.05,
    7: 1.04, 8: 1.08, 9: 1.03, 10: 1.06, 11: 1.24, 12: 1.38,
}

DISCOUNT_CHOICES = [0, 0, 0, 0, 5, 10, 15, 20, 30, 35]


def generate_raw_data():
    start_dt = date(2024, 1, 1)
    end_dt = date(2025, 12, 31)
    days = (end_dt - start_dt).days + 1

    store_weights = [s["weight"] for s in STORES]
    prod_weights = [p["cat_weight"] for p in PRODUCTS]

    raw_sales = []
    stockout_records = []
    tx_id = 100001

    for offset in range(days):
        cur_date = start_dt + timedelta(days=offset)
        is_weekend = cur_date.weekday() >= 5
        year_growth = 1.0 if cur_date.year == 2024 else 1.11
        base_daily = int(74 * SEASONALITY[cur_date.month] * (1.28 if is_weekend else 0.92) * year_growth)
        daily_orders = max(35, int(random.gauss(base_daily, 8)))

        for _ in range(daily_orders):
            store = random.choices(STORES, weights=store_weights, k=1)[0]
            prod = random.choices(PRODUCTS, weights=prod_weights, k=1)[0]

            # Introduce intentional realistic business pattern:
            # 1) High discounts (30-35%) in Elektronika & Buitinė technika erode margin heavily
            if prod["category"] in ("Elektronika", "Buitinė technika") and cur_date.month in (11, 12, 1):
                discount_pct = random.choice([0, 10, 15, 20, 30, 35])
            else:
                discount_pct = random.choice(DISCOUNT_CHOICES)

            qty = random.choices([1, 2, 3, 4], weights=[0.66, 0.22, 0.08, 0.04], k=1)[0]
            if prod["category"] == "Maistas ir gėrimai":
                qty = random.choices([1, 2, 3, 4, 5], weights=[0.35, 0.30, 0.18, 0.10, 0.07], k=1)[0]

            customer_id = f"CUST-{random.randint(10001, 24500)}"
            channel = random.choices(["Parduotuvė", "El. parduotuvė"], weights=[0.68, 0.32], k=1)[0]

            date_str = cur_date.isoformat()
            store_id_val = store["store_id"]
            qty_val = str(qty)

            # Inject ~1.4% realistic raw data dirtiness for ETL to clean
            r = random.random()
            if r < 0.004:
                date_str = cur_date.strftime("%Y/%m/%d")  # inconsistent date format
            elif r < 0.007:
                store_id_val = f" {store_id_val} "  # whitespace
            elif r < 0.010:
                store_id_val = ""  # missing store_id -> drop in ETL
            elif r < 0.013:
                qty_val = str(-qty)  # invalid negative quantity -> filter in ETL

            row = {
                "transaction_id": f"TX-{tx_id}",
                "sale_date": date_str,
                "store_id": store_id_val,
                "product_id": prod["product_id"],
                "customer_id": customer_id,
                "channel": channel,
                "quantity": qty_val,
                "unit_price": f"{prod['unit_price']:.2f}",
                "discount_pct": str(discount_pct),
            }
            raw_sales.append(row)

            # Inject ~0.4% exact duplicate rows
            if random.random() < 0.004:
                raw_sales.append(dict(row))

            tx_id += 1

        # Generate realistic stockout events (heavier on weekends in Klaipėda & Vilnius for top categories)
        for store in STORES:
            prob = 0.28 if (is_weekend and store["city"] in ("Klaipėda", "Vilnius")) else 0.08
            if random.random() < prob:
                hot_cats = ("Maistas ir gėrimai", "Namų apyvoka", "Elektronika")
                candidates = [p for p in PRODUCTS if p["category"] in hot_cats]
                p = random.choice(candidates)
                est_lost_units = random.randint(2, 9) if is_weekend else random.randint(1, 4)
                stockout_records.append({
                    "stockout_date": cur_date.isoformat(),
                    "store_id": store["store_id"],
                    "product_id": p["product_id"],
                    "is_weekend": 1 if is_weekend else 0,
                    "estimated_lost_units": est_lost_units,
                    "estimated_lost_revenue": round(est_lost_units * p["unit_price"], 2),
                })

    raw_path = RAW_DIR / "sales_raw.csv"
    with raw_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(raw_sales[0].keys()))
        writer.writeheader()
        writer.writerows(raw_sales)

    stock_path = CLEAN_DIR / "fact_stockouts.csv"
    with stock_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(stockout_records[0].keys()))
        writer.writeheader()
        writer.writerows(stockout_records)

    return raw_path, stock_path, stockout_records


def run_etl(raw_path, stockout_records):
    valid_stores = {s["store_id"] for s in STORES}
    prod_map = {p["product_id"]: p for p in PRODUCTS}

    stats = {
        "raw_rows_read": 0,
        "duplicates_removed": 0,
        "missing_store_dropped": 0,
        "invalid_quantity_dropped": 0,
        "date_formats_normalized": 0,
        "whitespace_trimmed": 0,
        "clean_rows_written": 0,
    }

    seen_tx = set()
    clean_sales = []

    with raw_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stats["raw_rows_read"] += 1
            tx = row["transaction_id"].strip()
            if tx in seen_tx:
                stats["duplicates_removed"] += 1
                continue
            seen_tx.add(tx)

            raw_store = row["store_id"]
            store_id = raw_store.strip()
            if raw_store != store_id and store_id:
                stats["whitespace_trimmed"] += 1
            if store_id not in valid_stores:
                stats["missing_store_dropped"] += 1
                continue

            qty = int(row["quantity"])
            if qty <= 0:
                stats["invalid_quantity_dropped"] += 1
                continue

            raw_date = row["sale_date"].strip()
            if "/" in raw_date:
                dt = datetime.strptime(raw_date, "%Y/%m/%d").date().isoformat()
                stats["date_formats_normalized"] += 1
            else:
                dt = raw_date

            prod = prod_map[row["product_id"]]
            unit_price = prod["unit_price"]
            unit_cost = prod["unit_cost"]
            disc = int(row["discount_pct"])
            gross_revenue = round(qty * unit_price, 2)
            net_revenue = round(gross_revenue * (1.0 - disc / 100.0), 2)
            cogs = round(qty * unit_cost, 2)
            gross_profit = round(net_revenue - cogs, 2)

            clean_sales.append({
                "transaction_id": tx,
                "sale_date": dt,
                "year_month": dt[:7],
                "year": int(dt[:4]),
                "store_id": store_id,
                "product_id": prod["product_id"],
                "customer_id": row["customer_id"],
                "channel": row["channel"],
                "quantity": qty,
                "unit_price": unit_price,
                "unit_cost": unit_cost,
                "discount_pct": disc,
                "gross_revenue": gross_revenue,
                "net_revenue": net_revenue,
                "cogs": cogs,
                "gross_profit": gross_profit,
            })

    stats["clean_rows_written"] = len(clean_sales)

    # Save clean dimension & fact CSVs
    with (CLEAN_DIR / "dim_stores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["store_id", "store_name", "city", "region", "store_size_sqm"])
        w.writeheader()
        for s in STORES:
            w.writerow({k: s[k] for k in ["store_id", "store_name", "city", "region", "store_size_sqm"]})

    with (CLEAN_DIR / "dim_products.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["product_id", "product_name", "category", "unit_price", "unit_cost"])
        w.writeheader()
        for p in PRODUCTS:
            w.writerow({k: p[k] for k in ["product_id", "product_name", "category", "unit_price", "unit_cost"]})

    with (CLEAN_DIR / "fact_sales.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(clean_sales[0].keys()))
        w.writeheader()
        w.writerows(clean_sales)

    (CLEAN_DIR / "data_quality_report.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build SQLite analytical database for SQL query verification
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE dim_stores (
            store_id TEXT PRIMARY KEY,
            store_name TEXT,
            city TEXT,
            region TEXT,
            store_size_sqm INTEGER
        );
        CREATE TABLE dim_products (
            product_id TEXT PRIMARY KEY,
            product_name TEXT,
            category TEXT,
            unit_price REAL,
            unit_cost REAL
        );
        CREATE TABLE fact_sales (
            transaction_id TEXT PRIMARY KEY,
            sale_date TEXT,
            year_month TEXT,
            year INTEGER,
            store_id TEXT,
            product_id TEXT,
            customer_id TEXT,
            channel TEXT,
            quantity INTEGER,
            unit_price REAL,
            unit_cost REAL,
            discount_pct INTEGER,
            gross_revenue REAL,
            net_revenue REAL,
            cogs REAL,
            gross_profit REAL
        );
        CREATE TABLE fact_stockouts (
            stockout_date TEXT,
            store_id TEXT,
            product_id TEXT,
            is_weekend INTEGER,
            estimated_lost_units INTEGER,
            estimated_lost_revenue REAL
        );
    """)
    cur.executemany(
        "INSERT INTO dim_stores VALUES (?, ?, ?, ?, ?)",
        [(s["store_id"], s["store_name"], s["city"], s["region"], s["store_size_sqm"]) for s in STORES],
    )
    cur.executemany(
        "INSERT INTO dim_products VALUES (?, ?, ?, ?, ?)",
        [(p["product_id"], p["product_name"], p["category"], p["unit_price"], p["unit_cost"]) for p in PRODUCTS],
    )
    cur.executemany(
        "INSERT INTO fact_sales VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [tuple(r.values()) for r in clean_sales],
    )
    cur.executemany(
        "INSERT INTO fact_stockouts VALUES (?, ?, ?, ?, ?, ?)",
        [(r["stockout_date"], r["store_id"], r["product_id"], r["is_weekend"], r["estimated_lost_units"], r["estimated_lost_revenue"]) for r in stockout_records],
    )
    conn.commit()
    conn.close()

    # Build compact multi-dimensional cube JSON for the interactive client-side dashboard
    cube = defaultdict(lambda: [0.0, 0.0, 0, 0])  # net_rev, profit, qty, orders
    disc_cube = defaultdict(lambda: [0.0, 0.0, 0])  # net_rev, profit, orders
    sku_cube = defaultdict(lambda: [0.0, 0.0, 0])  # net_rev, profit, qty

    store_city = {s["store_id"]: s["city"] for s in STORES}
    for r in clean_sales:
        city = store_city[r["store_id"]]
        cat = prod_map[r["product_id"]]["category"]
        ym = r["year_month"]
        key = f"{ym}|{city}|{cat}"
        cube[key][0] += r["net_revenue"]
        cube[key][1] += r["gross_profit"]
        cube[key][2] += r["quantity"]
        cube[key][3] += 1

        d = r["discount_pct"]
        tier = "0%" if d == 0 else ("5–15%" if d <= 15 else ("20%" if d == 20 else "30–35%"))
        dkey = f"{r['year']}|{city}|{cat}|{tier}"
        disc_cube[dkey][0] += r["net_revenue"]
        disc_cube[dkey][1] += r["gross_profit"]
        disc_cube[dkey][2] += 1

        skey = f"{r['year']}|{city}|{r['product_id']}"
        sku_cube[skey][0] += r["net_revenue"]
        sku_cube[skey][1] += r["gross_profit"]
        sku_cube[skey][2] += r["quantity"]

    stock_cube = defaultdict(lambda: [0, 0.0, 0])  # events, lost_rev, weekend_events
    for st in stockout_records:
        city = store_city[st["store_id"]]
        cat = prod_map[st["product_id"]]["category"]
        yr = st["stockout_date"][:4]
        key = f"{yr}|{city}|{cat}"
        stock_cube[key][0] += 1
        stock_cube[key][1] += st["estimated_lost_revenue"]
        stock_cube[key][2] += st["is_weekend"]

    dash_payload = {
        "etl_stats": stats,
        "cities": [s["city"] for s in STORES],
        "categories": [c[0] for c in CATEGORIES],
        "products": {p["product_id"]: {"name": p["product_name"], "category": p["category"], "price": p["unit_price"]} for p in PRODUCTS},
        "sales_cube": [
            [k, round(v[0], 2), round(v[1], 2), v[2], v[3]]
            for k, v in cube.items()
        ],
        "discount_cube": [
            [k, round(v[0], 2), round(v[1], 2), v[2]]
            for k, v in disc_cube.items()
        ],
        "sku_cube": [
            [k, round(v[0], 2), round(v[1], 2), v[2]]
            for k, v in sku_cube.items()
        ],
        "stockout_cube": [
            [k, v[0], round(v[1], 2), v[2]]
            for k, v in stock_cube.items()
        ],
    }

    js_path = DASH_DATA_DIR / "metrics.js"
    js_path.write_text("window.RETAIL_DATA = " + json.dumps(dash_payload, ensure_ascii=False) + ";\n", encoding="utf-8")
    (DASH_DATA_DIR / "metrics.json").write_text(json.dumps(dash_payload, ensure_ascii=False), encoding="utf-8")
    return stats


if __name__ == "__main__":
    raw_path, stock_path, stockouts = generate_raw_data()
    stats = run_etl(raw_path, stockouts)
    print("ETL completed:", json.dumps(stats, indent=2))
