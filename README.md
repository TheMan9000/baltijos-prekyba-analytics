# Baltijos Prekyba — Mažmeninės prekybos pardavimų ir atsargų analizė

Pilnas duomenų analitikos (*End-to-End*) portfelio projektas, apimantis **Python ETL duomenų valymą**, **PostgreSQL žvaigždės schemą ir analitines SQL užklausas**, **Power BI DAX modelį**, **SQL + AI (Groq / Gemini) analitiką** bei **interaktyvų analitinį skydelį naršyklėje**.

🌐 **Gyvas interaktyvus skydelis (Live Demo):** https://theman9000.github.io/baltijos-prekyba-analytics/

> **Tikslas:** Išanalizuoti 5 Lietuvos miestų mažmeninės prekybos tinklo 2024–2025 m. pardavimų bei atsargų trūkumo duomenis (~60 000 transakcijų), identifikuoti pelningumo praradimo priežastis ir pateikti konkrečias, duomenimis pagrįstas rekomendacijas vadovybei.

![Analitinio skydelio peržiūra](./dashboard_preview.png)

---

## Projekto architektūra

```text
data/raw/sales_raw.csv (60 150 „nešvarių“ įrašų)
        │
        ▼  scripts/generate_and_etl.py (Python ETL: dublikatai, datos, validacija)
data/clean/*.csv (Star Schema: fact_sales, fact_stockouts, dim_stores, dim_products)
        ├──► sql/01..04_*.sql           (PostgreSQL / SQLite CTE, LAG, DENSE_RANK, Pareto 80/20)
        ├──► scripts/ai_sql_analyst.py  (Python SQL + Gemini AI REST API mikroservisas)
        ├──► powerbi/dax_measures.md    (Power BI Desktop DAX formulės)
        └──► dashboard/index.html       (Interaktyvus BI skydelis su AI Analitiku ir Chart.js)
```

---

## Pagrindiniai rezultatai ir verslo įžvalgos

| Rodiklis (KPI) | 2024 m. | 2025 m. | Pokytis / Pastaba |
|---|---|---|---|
| **Grynosios pajamos** | 3 704 937 € | 4 164 776 € | **+12,4 % YoY** (iš viso 7,87 mln. €) |
| **Bendrasis pelnas** | 697 821 € | 790 207 € | **+13,2 % YoY** |
| **Bendroji marža (%)** | 18,83 % | 18,97 % | Aukščiausia Klaipėdoje (**19,25 %**) |
| **Švarių užsakymų skaičius** | 28 014 | 31 525 | Iš viso 59 539 (ETL pašalino 611 klaidų) |
| **Prarastos pajamos (Stockout)** | — | — | **203 140 €** per 2 m. (62 % — Klaipėdoje ir Vilniuje) |

### 4 konkrečios rekomendacijos verslui
1. **Apriboti 30–35 % nuolaidas (maržos erozija):** SQL analizė (`sql/03_store_category_discount.sql`) parodė, kad užsakymai su **30–35 % nuolaida** (1,36 mln. € apyvarta) generavo **-74 488 € nuostolį (-5,49 % marža)**, o 5–15 % nuolaidos išlaikė **+20,85 % maržą**. Rekomenduojama riboti nuolaidas iki 20 % arba naudoti rinkinių (*bundle*) kainodarą.
2. **Optimizuoti sandėlio papildymą prieš savaitgalius:** **Klaipėda Akropolis (64 496 €, 61 % savaitgaliais)** ir **Vilnius Ozas (61 787 €, 55 % savaitgaliais)** sudaro 62 % visų trūkumų nuostolių. Perkėlus papildymo užsakymus į ketvirtadienio vakarą, galima susigrąžinti didžiąją dalį šių prarastų pajamų.
3. **Pritaikyti mažesnių parduotuvių efektyvumo praktiką:** Nors Vilnius pirmauja pagal bendrą apyvartą (2,18 mln. €), **Panevėžys RYO (622,80 €/m²)** ir **Šiauliai Tilžė (613,93 €/m²)** generuoja didžiausias pajamas iš kvadratinio metro.
4. **Automatizuota duomenų kokybės kontrolė (ETL):** Prieš analizę Python ETL automatiškai pašalino **263 dublikatus**, **164 įrašus be parduotuvės ID**, **184 neigiamus kiekius**, suvienodino **261 klaidingo formato datą** ir išvalė **174 tarpų klaidas**.

---

## Kaip paleisti projektą lokaliai

1. **Paleisti duomenų generavimo ir ETL vamzdyną:**
   ```bash
   python scripts/generate_and_etl.py
   ```
2. **Atidaryti interaktyvų skydelį:** tiesiog atidarykite `dashboard/index.html` bet kurioje naršyklėje (nereikia serverio ar diegimo — veikia ir per **GitHub Pages**).
3. **Paleisti SQL + AI Analitiko backend servisą (pasirinktinai su tikru Gemini API):**
   ```bash
   # CLI režimas (tiesiogiai iš SQL duomenų bazės):
   python scripts/ai_sql_analyst.py --city "Klaipėda" --year 2025 --question "Kur prarandame pelną?"

   # REST API režimas naršyklės skydeliui (http://localhost:8000/api/analyze):
   set GEMINI_API_KEY=jusu_raktas
   python scripts/ai_sql_analyst.py --serve --port 8000
   ```
4. **Peržiūrėti SQL užklausas:** aplanke `sql/` rasite PostgreSQL schemą bei visas 4 analitines užklausas (`CTE`, `LAG()`, `DENSE_RANK()`, kaupiamąją Pareto 80/20 analizę).

---

**Autorius:** Laurynas Staškevičius · Informatika (Klaipėdos Valstybinė Kolegija) · `laurynasst3@gmail.com`
