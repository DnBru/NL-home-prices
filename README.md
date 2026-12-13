# NL Housing Affordability (`NL-home-prices`)

[![CI](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/DnBru/NL-home-prices/actions/workflows/ci.yml)

Open-source Dutch housing affordability data pipeline (`CBS StatLine` + `PDOK` -> `PostgreSQL/PostGIS` + `dbt`) and interactive `Streamlit` dashboard.

- **Data attribution:** CBS StatLine & PDOK Wijk- en Buurtkaart (CC-BY 4.0).
- **Status:** Phase 2 complete (CBS `83625NED` ingestion, Supabase `raw` loader & automated CI).
