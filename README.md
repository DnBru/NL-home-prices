# Dutch Housing Affordability Pipeline & Live Dashboard (`nl-housing-affordability`)

[![CI](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml)
[![Scheduled Warehouse Refresh](https://github.com/DnBru/NL-home-prices/actions/workflows/refresh.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/refresh.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Live Interactive Dashboard:** [https://nl-housing-db.streamlit.app](https://nl-housing-db.streamlit.app)

An end-to-end geospatial data engineering and time-series forecasting pipeline tracking housing affordability across **all 342 active Dutch municipalities** (1995–2025) down to the **wijk and buurt (neighbourhood)** level, backed by **PostgreSQL + PostGIS**, **dbt**, **statsmodels**, and **Streamlit**.

---

## Key 2024 Findings (National & G4 Benchmark)

All figures below are computed directly from CBS StatLine (`83625NED` sale prices and *Kerncijfers wijken en buurten* `84583NED`–`86059NED`), harmonised onto active 2025 municipal boundaries:

| Municipality / Benchmark | Avg Sale Price (2024) | Avg WOZ Value (2024) | Price-to-Income Ratio | Sale-to-WOZ Ratio |
| :--- | ---: | ---: | ---: | ---: |
| **Amsterdam** (`GM0363`) | €617,647 | €498,000 | **12.53×** | 1.24× |
| **Utrecht** (`GM0344`) | €519,924 | €451,000 | **11.06×** | 1.15× |
| **The Hague ('s-Gravenhage)** (`GM0518`) | €447,417 | €362,000 | **10.19×** | 1.24× |
| **Rotterdam** (`GM0599`) | €402,854 | €334,000 | **9.92×** | 1.21× |
| *NL National Median (342 municipalities)* | *€440,087* | *€380,000* | *10.74×* | *1.17×* |

- **National Spread (2024, 339/342 municipalities reporting income):**
  - *Least affordable:* Blaricum (15.60×), Laren (NH.) (15.52×), Bloemendaal (15.32×)
  - *Most affordable:* Terneuzen (6.94×), Brunssum (7.40×), Hulst (7.47×)
- **Valuation & Divergence Dynamics:**
  - **Sale-Price-to-WOZ Thermometer:** Tracks how far market transactions trade above lagged tax valuations (peaking nationally around the 2022 low-rate cycle before cooling in 2023 and re-accelerating through 2024–2025).
  - **Price Convergence ("Ripple / Catch-Up Effect"):** Cross-sectional analysis (`2019 = 100`) shows lower-priced peripheral and commuter municipalities compounding faster in percentage terms than already-expensive core markets.
  - **Intra-City Neighbourhood Spread:** Within major cities, neighbourhood-level (`buurt`) `P90–P10` WOZ-to-income spreads expose sharp micro-geographic inequality masked by municipal averages.

---

## Architecture

```text
CBS StatLine OData (83625NED + Kerncijfers 2019-2025 + 70739ned)   PDOK Wijk- en Buurtkaart WFS/GPKG
                              |                                                   |
                              +-------------------------+-------------------------+
                                                        v
                                      Python 3.12 Ingestion CLI (src/housing)
                                  Idempotent chunked loads -> PostgreSQL raw schema
                                                        |
                                                        v
                                       dbt-postgres + PostGIS (EPSG:4326)
                          staging -> int_region_codes_harmonised (386 -> 342 codes) -> marts
                                                        |
                                 +----------------------+----------------------+
                                 v                                             v
                  statsmodels ETS Forecaster                    Streamlit Multipage Dashboard
             3-yr projections + 2023-2025 backtest           National/Buurt maps, scissors index,
            (mart_forecast, mart_forecast_backtest)          ripple scatter & 80% CI fan charts
```

### Warehouse Footprint (Supabase PostgreSQL 17 + PostGIS 3.3)

| Mart Table | Rows | Grain & Purpose |
| :--- | ---: | :--- |
| `marts.mart_affordability` | 133,222 | Harmonised municipality/wijk/buurt panel (1995–2025): sale prices, WOZ, personal income, and valuation ratios |
| `marts.mart_buurt_map` | 118,312 | PostGIS polygons (`EPSG:4326`) joined to affordability metrics across 18,494 administrative geometries |
| `marts.mart_forecast` | 2,397 | 3-year ahead `statsmodels` ETS forecasts (2026–2028) with 80% prediction intervals across all 342 municipalities |
| `marts.mart_forecast_backtest` | 1,026 | Out-of-sample holdout backtest (trained ≤2022, evaluated on 2023–2025 actuals) |

---

## Methodology & Analytical Rigor

1. **Municipal Merger Harmonisation (1995–2025):** Dutch municipal amalgamations abolish historical `GM` codes over time. Using CBS classification history (`dbt/seeds/municipality_code_history.csv`), `int_region_codes_harmonised` maps 386 predecessor histories onto the **342 active municipalities** via population/dwelling-weighted aggregation—preventing broken time series for merged municipalities such as Voorne aan Zee (`GM1992`) or Dijk en Waard (`GM1980`).
2. **Two-Level Spatial Zoom:** CBS publishes transaction prices (`83625NED`) only at municipal (`GM`) and provincial (`PV`) levels, whereas sub-municipal neighbourhoods (`WK`/`BU`) report tax-assessed **WOZ values**. The dashboard pairs municipal **Sale-Price-to-Income** with neighbourhood **WOZ-to-Income**, converting PDOK polygons from `EPSG:28992` (RD New) to `EPSG:4326` with PostGIS geometry repair (`ST_MakeValid`) and dynamic payload simplification for fast national rendering.
3. **Adaptive ETS Forecasting & Out-of-Sample Backtesting (`analysis/forecast.py`):**
   - Long transaction price histories ($T \ge 10$, 31 annual observations) use damped additive trend `ETS(A, Ad, N)`; short post-2019 ratio panels ($T < 10$) select between `ETS(A, Ad, N)` and flat-level `ETS(A, N, N)` via `AICc` with estimated initialization to prevent small-sample trend overshoot, bridging CBS's 1-year income publication lag.
   - **Holdout Calibration (2023–2025 test window, trained through 2022 across 342 municipalities):** Median MAPE **11.66%** (mean MAPE **12.32%**), RMSE **€68,497**, and empirical 80% prediction-interval coverage of **32.2%** across one of the sharpest interest-rate inflection periods in recent Dutch housing history.
4. **Income Denominator Caveat:** CBS *Kerncijfers* reports **mean personal income per income recipient** (*gemiddeld persoonlijk inkomen per inkomensontvanger*). Because dual-earner households pool income when bidding on homes, personal-income multiples run higher than household-income mortgage multiples; all ratios should be interpreted consistently as a standardised cross-regional affordability index.

---

## Local Quickstart (Python 3.12)

```powershell
# 1. Clone and create virtual environment
git clone https://github.com/DnBru/NL-home-prices.git
cd NL-home-prices
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .

# 2. Configure PostgreSQL + PostGIS connection string in .env
# DATABASE_URL=postgresql+psycopg://user:password@host:5432/dbname

# 3. Verify database & PostGIS gate
python -c "from housing.db import check_connection; check_connection()"

# 4. Run ingestion, dbt transformations/tests, and ETS forecasts
python -m housing.cli ingest-prices
python -m housing.cli ingest-kerncijfers
python -m housing.cli ingest-pdok
dbt seed --project-dir dbt --profiles-dir dbt --full-refresh
dbt build --project-dir dbt --profiles-dir dbt
python -m housing.cli forecast

# 5. Launch the dashboard locally
streamlit run app/Home.py --server.headless false
```

---

## Quality Gates & CI/CD

- **Continuous Integration (`.github/workflows/ci.yml`):** Enforces `ruff check .`, `ruff format --check .`, and `pytest -v` on every push and pull request.
- **Data Quality (`dbt/models/`):** Schema + custom range assertions across staging, intermediate, and mart models (zero leaked abolished `GM` codes, valid PostGIS geometries, bounded affordability ratios).
- **Scheduled Refresh (`.github/workflows/refresh.yml`):** Monthly automated GitHub Actions pipeline re-ingesting CBS/PDOK releases, running `dbt build`, and refreshing `statsmodels` forecasts and holdout backtests in Supabase.

---

## License

Released under the [MIT License](LICENSE). Data sourced from [CBS StatLine](https://opendata.cbs.nl) and [PDOK](https://www.pdok.nl) (CC-BY 4.0).
