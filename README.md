# Dutch Housing Affordability Pipeline & PostGIS Dashboard

[![CI](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml)
[![Scheduled Data Refresh](https://github.com/DnBru/NL-home-prices/actions/workflows/refresh.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/refresh.yml)
[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://nl-housing-db.streamlit.app)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Live Dashboard:** **[https://nl-housing-db.streamlit.app](https://nl-housing-db.streamlit.app)**

An end-to-end, open-source analytics engineering pipeline and interactive spatial dashboard tracking **31 years of Dutch housing affordability (1995?2025)** from municipal transaction prices down to individual neighbourhood (*buurt*) WOZ valuations.

Currently scoped via YAML configuration to **120 Randstad municipalities** across **Utrecht (`PV26`)**, **Noord-Holland (`PV27`)**, and **Zuid-Holland (`PV28`)** ? covering **48,751** harmonised time-series rows and **42,673** PostGIS polygon-year records.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Sources["Open Government APIs (CC-BY 4.0)"]
        CBS1["CBS StatLine 83625NED<br/>Sale Prices (1995?2025)"]
        CBS2["CBS Kerncijfers (7 Tables)<br/>WOZ & Personal Income (2019?2025)"]
        CBS3["CBS Gebieden 86059NED<br/>Province -> Gemeente Spine"]
        PDOK["PDOK WFS 2025<br/>Gemeente / Wijk / Buurt Polygons"]
    end

    subgraph Ingest["Python 3.12 Ingestion CLI"]
        PY["housing.cli ingest & load<br/>OData pagination + EPSG:28992 -> 4326"]
    end

    subgraph Warehouse["Supabase PostgreSQL 17 + PostGIS 3.3"]
        RAW[("raw.*<br/>Idempotent TRUNCATE + load")]
        DBT["dbt-postgres DAG<br/>staging -> intermediate -> marts<br/>+ 35 data-quality tests"]
        MARTS[("marts.mart_affordability<br/>marts.mart_buurt_map")]
    end

    subgraph Ops["Automation & Serving"]
        GHA["GitHub Actions<br/>ci.yml (PRs) + refresh.yml (Mon/Thu cron)"]
        APP["Streamlit Community Cloud<br/>Plotly PostGIS Choropleths + Dark Mode"]
    end

    CBS1 & CBS2 & CBS3 & PDOK --> PY --> RAW --> DBT --> MARTS --> APP
    GHA -.->|"triggers CLI + dbt build"| PY
```

---

## Key Randstad Findings (2024?2025)

Affordability is measured as a transparent **Price-to-Income Ratio** (`avg_sale_price_eur / avg_income_recipient_eur` at municipality level; `avg_woz_eur / avg_income_recipient_eur` at *wijk* and *buurt* levels):

- **Regional Baseline:** Across all **120 Randstad municipalities**, the median municipal price-to-income ratio reached **11.21x** in 2024 (median transaction price **EUR 502,884**, rising further to **EUR 530,604** in 2025).
- **2.1x Regional Spread:** Ratios span from **7.56x in Den Helder** (EUR 291,964), **8.45x in Schiedam**, and **8.61x in Vlaardingen** up to **15.60x in Blaricum** (EUR 993,994), **15.52x in Laren** (EUR 1,047,685), and **15.32x in Bloemendaal** (EUR 1,043,333).
- **G4 Urban Divergence (2024):**
  | Municipality | Price-to-Income Ratio | Avg Sale Price | Avg Personal Income |
  | :--- | ---: | ---: | ---: |
  | **Amsterdam (`GM0363`)** | **12.53x** | EUR 617,647 | EUR 49,300 |
  | **Utrecht (`GM0344`)** | **11.06x** | EUR 519,924 | EUR 47,000 |
  | **'s-Gravenhage (`GM0518`)** | **10.19x** | EUR 447,417 | EUR 43,900 |
  | **Rotterdam (`GM0599`)** | **9.92x** | EUR 402,854 | EUR 40,600 |
- **Intra-City Neighbourhood Dispersion:** Drilling down to the **4,329 residential *buurten*** with published WOZ-to-income ratios reveals 2x?3x affordability gaps *inside* individual cities that municipal averages mask.

---

## Engineering Highlights

- **31-Year Municipal Merger Harmonisation (`dbt`):** Dutch municipalities merge frequently. `dbt/seeds/municipality_code_history.csv` and `int_region_codes_harmonised` map abolished `GM` codes forward to their 2025 successors using **population-weighted pre-merger prices** ? producing unbroken 1995?2025 curves for merged municipalities such as *Voorne aan Zee (`GM1992`)*, *Dijk en Waard (`GM1980`)*, *Purmerend (`GM0439`)*, and *Amsterdam + Weesp (`GM0363`)*.
- **Two-Level PostGIS Spatial Pipeline:** Reprojects PDOK *Wijk- en Buurtkaart 2025* boundaries from Dutch RD New (`EPSG:28992`) to `EPSG:4326`, strips water bodies (`water = 'NEE'`), repairs mixed geometries into valid `MultiPolygon` shapes, and serves coordinate-rounded GeoJSON (`ST_AsGeoJSON(..., 5)`) straight from PostGIS.
- **Config-Driven Scaling (`Zero-Rewrite`):** All table IDs, OData column mappings, and geographic filters live in `config/sources.yml` and `config/municipalities.yml` (`municipalities` -> `provinces` -> `all`).
- **Coverage-Aware Dashboard & Persistent Dark Mode:** Automatically defaults each layer/metric pair to the latest year with >= 50% non-null CBS publication coverage (handling CBS's 1?2 year neighbourhood income lag gracefully) and supports full Light/Dark theme persistence across multipage views.
- **Automated Testing & Twice-Weekly Cloud Refresh:** Guarded by **14 `pytest` unit tests**, **Ruff** lint/format gates (`ci.yml`), **35 `dbt` data-quality tests**, and a scheduled GitHub Actions refresh (`refresh.yml`) every Monday and Thursday at 05:00 UTC.

---

## Methodology & Data Caveats

1. **Personal vs. Household Income:** CBS *Kerncijfers Wijken en Buurten* publishes **average personal income per income recipient** (*gemiddeld persoonlijk inkomen per inkomensontvanger*) at neighbourhood resolution much earlier and more completely than household disposable income. Dual-earner households therefore experience a lower effective household price-to-income multiple than the single-earner baseline shown here.
2. **Sale Prices vs. WOZ Valuations:** Municipal (`Gemeente`) ratios use realised arms-length dwelling sale prices (`83625NED`), whereas district (`Wijk`) and neighbourhood (`Buurt`) ratios use mean municipal tax valuations (*WOZ-waarde*), which trail market transaction prices by roughly 12 months (January 1 valuation reference date).
3. **Privacy Suppression:** CBS suppresses income and WOZ values in low-population or non-residential zones (e.g., port terminals, business parks, polders). The map renders suppressed polygons distinctly rather than dropping them.

---

## Repository Structure

```text
nl-housing-affordability/
|-- .github/workflows/
|   |-- ci.yml                  # Ruff lint, Ruff format, and Pytest on every push/PR
|   `-- refresh.yml             # Twice-weekly cron + manual cloud ingest -> load -> dbt build
|-- .streamlit/config.toml      # Deterministic base theme & headless server settings
|-- app/
|   |-- Home.py                 # Executive KPIs, Top/Bottom 10 rankings & full table
|   |-- data_access.py          # Pooled SQLAlchemy/psycopg v3 + cached PostGIS queries
|   |-- components/             # Theme palettes, Dark Mode CSS & pure Plotly builders
|   `-- pages/                  # 1_Map.py (Gemeente/Wijk/Buurt), 2_Trends.py, 3_About.py
|-- config/
|   |-- municipalities.yml      # Active geographic scope (municipalities / provinces / all)
|   `-- sources.yml             # CBS StatLine OData table IDs & PDOK WFS layer mappings
|-- dbt/
|   |-- seeds/                  # municipality_code_history.csv (1995-2025 merger lineage)
|   |-- models/staging/         # stg_cbs_prices, stg_cbs_kerncijfers, stg_pdok_areas
|   |-- models/intermediate/    # int_region_codes_harmonised
|   |-- models/marts/           # mart_affordability, mart_buurt_map + schema tests
|   `-- tests/                  # Custom SQL integrity assertions
|-- src/housing/
|   |-- cli.py                  # Unified `python -m housing.cli {ingest,load,dbt}`
|   |-- db.py & settings.py     # Pydantic settings & PostGIS connection verification
|   |-- ingest/                 # CBS OData paginator (`cbs.py`) & PDOK WFS client (`pdok.py`)
|   `-- load.py                 # Idempotent raw schema loaders
`-- tests/                      # Fast, DB-free unit tests for ingestion, spatial & UI logic
```

---

## Quickstart (Run Locally)

**Prerequisites:** Python **3.12** and a PostgreSQL + PostGIS database (`DATABASE_URL` in `.env`).

```powershell
# 1. Create and activate virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install runtime + developer dependencies
pip install -r requirements-dev.txt
pip install -e .

# 3. Configure database connection
Copy-Item .env.example .env
# Edit .env and set DATABASE_URL=postgresql+psycopg://...

# 4. Run end-to-end pipeline (ingest -> load -> dbt build)
python -m housing.cli ingest --only all
python -m housing.cli load --only all
python -m housing.cli dbt deps
python -m housing.cli dbt build

# 5. Launch the dashboard & run quality checks
streamlit run app/Home.py
ruff check .
pytest -v
```

---

## Data Attribution & License

- **Statistical Data:** Statistics Netherlands (**CBS StatLine** ? tables `83625NED`, `86059NED`, and *Kerncijfers Wijken en Buurten* 2019?2025), licensed under **[CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/)**.
- **Geospatial Boundaries:** CBS / Kadaster via **PDOK** (*Wijk- en Buurtkaart 2025* WFS), licensed under **[CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/)**.
- **Source Code:** Released under the **[MIT License](LICENSE)**.
