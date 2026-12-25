# Zippto Night Owl

India AI Open, Round 2 (Data Analyst, Gen AI). Zippto started 00:00–04:00 delivery in 4 cities and gave a random half of customers free night delivery. **Do nights pay, and does free delivery build a habit?**

**Short answer:** not yet. Nights lose ₹24 an order (−₹7.15 lakh in 8 weeks) because the Gurugram and Hyderabad night stores do about 23 orders a night and need about 39 to break even. Free delivery raised night orders 15% on average, but the lift went from 37% in week 1 to zero by week 8, didn't carry over to day orders, and cost ₹7.75 of margin per customer. My recommendation: end free delivery, keep Bengaluru and Mumbai, pause or shrink Gurugram and Hyderabad.

| Deliverable | Where |
|---|---|
| Report + 1-page CFO memo (PDF) | [`report/Zippto_Night_Owl_Report.pdf`](report/Zippto_Night_Owl_Report.pdf) |
| M1 data cleaning (SQL, logged before/after counts) | [`sql/01_clean.sql`](sql/01_clean.sql) |
| M2 unit economics | [`sql/02_unit_economics.sql`](sql/02_unit_economics.sql) |
| M3 the 12 questions | [`sql/03_business_questions.sql`](sql/03_business_questions.sql) |
| M4 experiment (user-level table + stats) | [`sql/04_experiment.sql`](sql/04_experiment.sql), notebook |
| End-to-end notebook (runs all SQL, stats, charts, bonus) | [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb) |
| M5 live dashboard | [zippto-night-owl-guna.streamlit.app](https://zippto-night-owl-guna.streamlit.app) (code: [`dashboard/app.py`](dashboard/app.py)) |
| Result tables as CSV | [`outputs/`](outputs/) |

## Dashboard tabs

Filters on every tab: city, hour band, week range, experiment group. KPIs: orders, GMV, AOV, margin per order, repeat rate, on-time %.

* **Trends**: weekly orders and margin per order by city
* **Hour bands & cities**: margin per order by hour band, hour band × city heat table, cost waterfall
* **Experiment**: night orders per 1,000 assigned customers by group, margin by group, full readout, weekly novelty chart
* **Drill-down**: city → store → week → individual orders
* **Forecast & habit**: 4-week night forecast with 80% interval and backtest, day orders of night buyers vs matched customers
* **Data quality**: every cleaning step with rows before/after
* **Ask the data**: plain-English questions turned into SQL by Claude (needs `ANTHROPIC_API_KEY` in Streamlit secrets); example questions work without a key

## Run it

```bash
pip install -r requirements.txt
python tools/build_notebook.py                     # (re)writes notebooks/analysis.ipynb from source
jupyter nbconvert --to notebook --execute --inplace notebooks/analysis.ipynb
python tools/build_report.py                       # report/report.md -> PDF
streamlit run dashboard/app.py
```

On first run the notebook unzips the original dataset (`data/raw/zippto_night_owl_v1.zip`, as provided), builds `zippto.duckdb` and writes the files the dashboard reads into `dashboard/data/`.

## Key definitions

* **Night** = order placed 00:00–03:59 **IST** (legacy_pos timestamps are UTC and are converted).
* **Contribution margin** = 22% × (GMV − discount − refund) + delivery fee − rider cost by hour − ₹7 packaging −
  night store cost (₹2,300 per night-enabled store per night since launch, spread over that store-night's delivered orders).
* **Refunds** are attached to the original order (not the refund timestamp). **Cancelled** orders carry no revenue or cost.
* **Experiment margin** uses variable margin (before the fixed store cost), per assigned customer (intention to treat).
* **Repeat rate** (dashboard) = share of customers in the current selection with 2+ orders in it.

## Ask the data (bonus)

Type a question and Claude writes one DuckDB `SELECT`. The app checks it's a single read-only query, runs it with file access off, and shows the SQL next to the answer. Live questions need `ANTHROPIC_API_KEY` in Streamlit secrets; the example questions and the rest of the dashboard work without it.
