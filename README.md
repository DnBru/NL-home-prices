# NL Housing Affordability (`NL-home-prices`)

[![CI](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml)

Open-source Dutch housing affordability data pipeline (`CBS StatLine` + `PDOK` -> `PostgreSQL/PostGIS` + `dbt`) and interactive `Streamlit` dashboard.

- **Data attribution:** CBS StatLine & PDOK Wijk- en Buurtkaart (CC-BY 4.0).
- **Coverage:** 120 Randstad municipalities across Utrecht (`PV26`), Noord-Holland (`PV27`), and Zuid-Holland (`PV28`) - municipal sale-price ratios (1995-2025, merger-stitched) and *wijk/buurt* WOZ-to-income spatial marts (2019-2025).
- **Run locally:** `streamlit run app/Home.py`
- **Status:** Phase 5 complete (multipage `Streamlit` + `Plotly` PostGIS app with Light/Dark theme toggle, 28 `dbt` data tests & 13 `pytest` unit tests passing).
