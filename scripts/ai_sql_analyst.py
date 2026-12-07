"""
SQL + AI Analyst Microservice (Zero external dependencies — Python 3 stdlib)
Connects to the relational retail database (SQLite / PostgreSQL-ready), runs
parameterized analytical SQL queries for the selected filters, and sends the
grounded SQL results to the Gemini API (or runs deterministic fallback analysis
if GEMINI_API_KEY is not configured).

Usage:
  1) CLI mode:
     python scripts/ai_sql_analyst.py --city Klaipėda --year 2025 --question "Kur prarandame pelną?"
  2) REST API server mode (used by dashboard/index.html):
     set GEMINI_API_KEY=your_key_here   (optional)
     python scripts/ai_sql_analyst.py --serve --port 8000
"""

import argparse
import json
import os
import sqlite3
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "retail_analytics.db"


def query_sql_context(year="ALL", city="ALL", category="ALL"):
    """Executes parameterized SQL queries against the retail database and returns structured KPIs."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    where = ["1=1"]
    params = []
    if year and year != "ALL":
        where.append("f.year = ?")
        params.append(int(year))
    if city and city != "ALL":
        where.append("s.city = ?")
        params.append(city)
    if category and category != "ALL":
        where.append("p.category = ?")
        params.append(category)
    where_sql = " AND ".join(where)

    # 1. Core KPIs
    kpi_row = cur.execute(
        f"""
        SELECT
            COUNT(DISTINCT f.transaction_id) AS orders,
            COALESCE(SUM(f.quantity), 0) AS units,
            ROUND(COALESCE(SUM(f.net_revenue), 0), 2) AS net_revenue,
            ROUND(COALESCE(SUM(f.gross_profit), 0), 2) AS gross_profit,
            ROUND(100.0 * COALESCE(SUM(f.gross_profit), 0) / NULLIF(SUM(f.net_revenue), 0), 2) AS margin_pct
        FROM fact_sales f
        JOIN dim_stores s ON s.store_id = f.store_id
        JOIN dim_products p ON p.product_id = f.product_id
        WHERE {where_sql}
        """,
        params,
    ).fetchone()

    # 2. Discount margin erosion
    disc_rows = cur.execute(
        f"""
        SELECT
            CASE
                WHEN f.discount_pct = 0 THEN '0%'
                WHEN f.discount_pct BETWEEN 5 AND 15 THEN '5-15%'
                WHEN f.discount_pct = 20 THEN '20%'
                ELSE '30-35%'
            END AS tier,
            COUNT(*) AS orders,
            ROUND(SUM(f.net_revenue), 2) AS revenue,
            ROUND(SUM(f.gross_profit), 2) AS profit,
            ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2) AS margin_pct
        FROM fact_sales f
        JOIN dim_stores s ON s.store_id = f.store_id
        JOIN dim_products p ON p.product_id = f.product_id
        WHERE {where_sql}
        GROUP BY tier
        ORDER BY margin_pct ASC
        """,
        params,
    ).fetchall()

    # 3. Stockout losses
    st_where = ["1=1"]
    st_params = []
    if year and year != "ALL":
        st_where.append("substr(st.stockout_date, 1, 4) = ?")
        st_params.append(str(year))
    if city and city != "ALL":
        st_where.append("s.city = ?")
        st_params.append(city)
    if category and category != "ALL":
        st_where.append("p.category = ?")
        st_params.append(category)

    stock_row = cur.execute(
        f"""
        SELECT
            COUNT(*) AS events,
            COALESCE(SUM(st.is_weekend), 0) AS weekend_events,
            ROUND(COALESCE(SUM(st.estimated_lost_revenue), 0), 2) AS lost_revenue
        FROM fact_stockouts st
        JOIN dim_stores s ON s.store_id = st.store_id
        JOIN dim_products p ON p.product_id = st.product_id
        WHERE {' AND '.join(st_where)}
        """,
        st_params,
    ).fetchone()

    # 4. Top & lowest-margin SKUs
    top_skus = cur.execute(
        f"""
        SELECT p.product_name, p.category, ROUND(SUM(f.net_revenue), 2),
               ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2)
        FROM fact_sales f
        JOIN dim_stores s ON s.store_id = f.store_id
        JOIN dim_products p ON p.product_id = f.product_id
        WHERE {where_sql}
        GROUP BY p.product_id
        ORDER BY SUM(f.net_revenue) DESC
        LIMIT 3
        """,
        params,
    ).fetchall()

    worst_margin_skus = cur.execute(
        f"""
        SELECT p.product_name, p.category, ROUND(SUM(f.net_revenue), 2),
               ROUND(SUM(f.gross_profit), 2),
               ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2)
        FROM fact_sales f
        JOIN dim_stores s ON s.store_id = f.store_id
        JOIN dim_products p ON p.product_id = f.product_id
        WHERE {where_sql}
        GROUP BY p.product_id
        ORDER BY (SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0)) ASC
        LIMIT 3
        """,
        params,
    ).fetchall()

    conn.close()

    return {
        "filters": {"year": year, "city": city, "category": category},
        "kpis": {
            "orders": kpi_row[0],
            "units": kpi_row[1],
            "net_revenue_eur": kpi_row[2],
            "gross_profit_eur": kpi_row[3],
            "gross_margin_pct": kpi_row[4],
        },
        "discounts": [
            {"tier": r[0], "orders": r[1], "revenue_eur": r[2], "profit_eur": r[3], "margin_pct": r[4]}
            for r in disc_rows
        ],
        "stockouts": {
            "events": stock_row[0],
            "weekend_events": stock_row[1],
            "weekend_share_pct": round(100.0 * stock_row[1] / stock_row[0], 1) if stock_row[0] else 0.0,
            "lost_revenue_eur": stock_row[2],
        },
        "top_skus": [{"name": r[0], "category": r[1], "revenue_eur": r[2], "margin_pct": r[3]} for r in top_skus],
        "lowest_margin_skus": [
            {"name": r[0], "category": r[1], "revenue_eur": r[2], "profit_eur": r[3], "margin_pct": r[4]}
            for r in worst_margin_skus
        ],
    }


def resolve_gemini_models(api_key):
    """Returns prioritized list of Free-Tier-friendly Gemini generateContent models."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    with urllib.request.urlopen(url, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    blocked = ("embedding", "imagen", "veo", "tts", "audio", "robotics", "computer-use", "image", "omni", "thinking")
    models = [
        m["name"] for m in data.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and "gemini" in m["name"].lower()
        and not any(b in m["name"].lower() for b in blocked)
    ]

    def score(name):
        n = name.lower()
        if "flash-lite" in n and "preview" not in n:
            return 100
        if "flash-latest" in n:
            return 95
        if "flash-lite" in n:
            return 90
        if "2.5-flash" in n and "preview" not in n:
            return 85
        if "2.0-flash" in n and "exp" not in n:
            return 80
        if "flash" in n and "exp" not in n and "preview" not in n:
            return 75
        if "flash" in n:
            return 60
        return 30

    ranked = sorted(set(models), key=score, reverse=True)
    if not ranked:
        raise RuntimeError("No active Gemini generateContent model found for this API key.")
    return ranked[:6]


def call_gemini(sql_context, question, api_key):
    """Calls Gemini REST API with automatic fallback across Free-Tier-eligible models."""
    prompt = (
        "Tu esi vyresnysis mažmeninės prekybos duomenų analitikas. Remkis TIK žemiau pateiktais tiksliais SQL "
        "duomenimis (neišgalvok jokių skaičių). Atsakyk aiškia, profesionalia lietuvių kalba per 4-6 trumpus "
        "punktus: įvertink situaciją, nurodyk pagrindinę riziką ir duok 2 konkrečius verslo veiksmus.\n\n"
        f"Vartotojo klausimas: {question}\n\n"
        f"SQL duomenų suvestinė (JSON):\n{json.dumps(sql_context, ensure_ascii=False, indent=2)}"
    )
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    last_err = None
    for model_name in resolve_gemini_models(api_key):
        url = f"https://generativelanguage.googleapis.com/v1beta/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code not in (404, 429):
                raise
    raise last_err or RuntimeError("All candidate Gemini models returned quota/404 errors.")


def _fmt_int(val):
    return f"{val:,.0f}".replace(",", " ")


def deterministic_analysis(ctx, question):
    """Deterministic grounded analytical engine used when no external LLM API key is provided."""
    k = ctx["kpis"]
    st = ctx["stockouts"]
    worst_disc = next((d for d in ctx["discounts"] if d["tier"] == "30-35%"), None)
    top_sku = ctx["top_skus"][0] if ctx["top_skus"] else None
    low_sku = ctx["lowest_margin_skus"][0] if ctx["lowest_margin_skus"] else None

    scope = f"{ctx['filters']['city']} / {ctx['filters']['category']} ({ctx['filters']['year']})"
    lines = [
        f"**SQL analitinė apžvalga ({scope}):**",
        f"• Bendros pajamos siekia **{_fmt_int(k['net_revenue_eur'])} €**, grynasis pelnas — **{_fmt_int(k['gross_profit_eur'])} €** (marža **{k['gross_margin_pct']}%**, {_fmt_int(k['orders'])} užsakymų).",
    ]
    if worst_disc and worst_disc["profit_eur"] < 0:
        lines.append(
            f"• **Pagrindinė pelno nutekėjimo vieta:** 30–35 % nuolaidų segmentas ({_fmt_int(worst_disc['orders'])} užsakymų) generuoja **{_fmt_int(worst_disc['profit_eur'])} € nuostolį ({worst_disc['margin_pct']}% marža)**. Rekomenduojama riboti nuolaidas iki 20 %."
        )
    if st["lost_revenue_eur"] > 0:
        lines.append(
            f"• **Atsargų rizika (Stockout):** prarasta apie **{_fmt_int(st['lost_revenue_eur'])} €** pajamų ({st['events']} atv., iš jų **{st['weekend_share_pct']}%** savaitgaliais). Verta perkelti papildymą į ketvirtadienio vakarą."
        )
    if top_sku and low_sku:
        lines.append(
            f"• **Prekių struktūra:** didžiausią apyvartą generuoja *{top_sku['name']}* ({_fmt_int(top_sku['revenue_eur'])} €), o žemiausia marža fiksuota *{low_sku['name']}* ({low_sku['margin_pct']}%)."
        )
    return "\n".join(lines)


def call_groq(sql_context, question, api_key):
    """Calls Groq OpenAI-compatible API with automatic active model discovery."""
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}", "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    blocked = ("whisper", "guard", "safeguard", "orpheus", "allam", "tts", "embedding")
    models = [m["id"] for m in data.get("data", []) if not any(b in m["id"].lower() for b in blocked)]
    models.sort(key=lambda m: (100 if "gpt-oss-120b" in m else 90 if "qwen" in m else 85 if "gpt-oss-20b" in m else 50), reverse=True)
    prompt = (
        "Tu esi vyresnysis mažmeninės prekybos duomenų analitikas. Remkis TIK žemiau pateiktais tiksliais SQL "
        "duomenimis (neišgalvok jokių skaičių). Atsakyk aiškia, profesionalia lietuvių kalba per 4-6 trumpus "
        "punktus: įvertink situaciją, nurodyk pagrindinę riziką ir duok 2 konkrečius verslo veiksmus.\n\n"
        f"Vartotojo klausimas: {question}\n\n"
        f"SQL duomenų suvestinė (JSON):\n{json.dumps(sql_context, ensure_ascii=False, indent=2)}"
    )
    for model_id in models[:5]:
        payload = json.dumps({"model": model_id, "messages": [{"role": "user", "content": prompt}], "temperature": 0.3}).encode("utf-8")
        r = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                out = json.loads(resp.read().decode("utf-8"))
            return model_id, out["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code not in (404, 429):
                raise
    raise RuntimeError("No active Groq chat model responded.")


def analyze(year="ALL", city="ALL", category="ALL", question="Apžvelk dabartinę situaciją ir rizikas", api_key=None):
    ctx = query_sql_context(year=year, city=city, category=category)
    key = api_key or os.environ.get("GROQ_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if key:
        try:
            if key.startswith("gsk_"):
                model_id, text = call_groq(ctx, question, key)
                return {"mode": f"groq-live-sql ({model_id})", "answer": text, "sql_context": ctx}
            text = call_gemini(ctx, question, key)
            return {"mode": "gemini-live-sql", "answer": text, "sql_context": ctx}
        except (urllib.error.URLError, KeyError, Exception) as exc:
            fallback = deterministic_analysis(ctx, question)
            return {"mode": f"sql-fallback ({exc})", "answer": fallback, "sql_context": ctx}
    return {"mode": "sql-engine", "answer": deterministic_analysis(ctx, question), "sql_context": ctx}


class AnalystHandler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/analyze":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        result = analyze(
            year=body.get("year", "ALL"),
            city=body.get("city", "ALL"),
            category=body.get("category", "ALL"),
            question=body.get("question", "Apžvelk dabartinę situaciją ir rizikas"),
            api_key=body.get("api_key"),
        )
        encoded = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SQL + AI Retail Analyst Service")
    parser.add_argument("--serve", action="store_true", help="Start local REST API server")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--year", default="ALL")
    parser.add_argument("--city", default="ALL")
    parser.add_argument("--category", default="ALL")
    parser.add_argument("--question", default="Įvertink dabartinę pardavimų ir maržos situaciją")
    args = parser.parse_args()

    if args.serve:
        print(f"SQL + AI Analyst REST API running on http://localhost:{args.port}/api/analyze")
        HTTPServer(("127.0.0.1", args.port), AnalystHandler).serve_forever()
    else:
        res = analyze(args.year, args.city, args.category, args.question)
        print(f"[{res['mode']}]\n{res['answer']}")
