# NL Housing Affordability (`NL-home-prices`)

[![CI](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml)

Open-source Dutch housing affordability data pipeline (`CBS StatLine` + `PDOK` -> `PostgreSQL/PostGIS` + `dbt`) and interactive `Streamlit` dashboard.

- **Data attribution:** CBS StatLine & PDOK Wijk- en Buurtkaart (CC-BY 4.0).
- **Coverage:** 120 Randstad municipalities across Utrecht (`PV26`), Noord-Holland (`PV27`), and Zuid-Holland (`PV28`) - municipal sale-price ratios (1995-2025, merger-stitched) and *wijk/buurt* WOZ-to-income spatial marts (2019-2025).
- **Status:** Phase 4 complete (`PDOK` PostGIS geometries, `mart_buurt_map`, 28 `dbt` data tests & 10 `pytest` unit tests passing).
