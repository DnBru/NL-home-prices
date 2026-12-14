"""Methodology, caveats, pipeline architecture, and CC-BY 4.0 data attribution."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from app.components.filters import (  # noqa: E402
    render_sidebar_footer,
    render_sidebar_theme,
)

st.set_page_config(
    page_title="Methodology & Caveats | NL Housing",
    page_icon="\u2139\ufe0f",
    layout="wide",
)

render_sidebar_theme()
render_sidebar_footer()

st.title("Methodology, Data Caveats & Pipeline Architecture")

st.markdown("""
### 1. Two-Level Affordability Metric
Dutch public statistics report realized transaction prices and tax valuations at
different geographic resolutions. Rather than interpolating missing neighbourhood
sales, this dashboard uses a transparent two-level metric:

* **Municipality Level (`Gemeente`, 1995-2025):** Realized average purchase price of
  existing owner-occupied dwellings (`CBS 83625NED`) divided by average personal
  income (`price_to_income_ratio`).
* **District & Neighbourhood Level (`Wijk` & `Buurt`, 2019-2025):** Average municipal
  property tax valuation (`GemiddeldeWOZWaardeVanWoningen` from annual CBS
  *Kerncijfers wijken en buurten* tables) divided by average personal income
  (`woz_to_income_ratio`). Official WOZ valuations reference January 1 of the prior
  calendar year and therefore trail fast-moving market transactions by ~12 months.

---

### 2. Personal vs. Household Income Caveat
In CBS *Kerncijfers wijken en buurten*, the most consistently populated income
denominator across small neighbourhoods is **average personal income per income
recipient** (`GemiddeldInkomenPerInkomensontvanger`, converted from CBS thousands of
EUR to exact EUR).

* **Interpretation:** A `12.0x` price-to-personal-income ratio represents the multiple
  for a **single average income recipient** — not a dual-earner household. For a
  two-income household, the equivalent household ratio is typically `6.0x-8.0x`.
* Because the same denominator is used across all 120 municipalities and ~5,500
  *buurten*, cross-regional and year-over-year comparisons remain consistent.

---

### 3. CBS Tax Lag & Privacy Suppression
* **18-Month Income Publication Lag:** Municipal property registers publish WOZ
  valuations early each year (giving ~86% neighbourhood WOZ coverage through **2025**),
  whereas CBS derives neighbourhood income from finalized *Belastingdienst* tax
  returns (~18 months later). The Map and Overview pages automatically select the most
  recent year with >=50% data coverage for your chosen metric while allowing manual
  exploration of newer WOZ-only years.
* **Small-Cell Suppression:** CBS suppresses income and WOZ values in industrial
  zones, ports, parks, and low-population *buurten* to protect resident privacy.
  Suppressed polygons are rendered in translucent grey rather than dropped so city
  geography stays intact.

---

### 4. Municipal Merger Harmonisation
Dutch municipalities merge frequently. Without code harmonisation, newly formed
municipalities lose decades of historical price context before their creation date.

* **Asymmetric Harmonisation (`int_region_codes_harmonised`):** Historical `83625NED`
  sale prices for dissolved predecessor codes (Brielle, Hellevoetsluis, and Westvoorne
  -> `GM1992` **Voorne aan Zee**; Heerhugowaard and Langedijk -> `GM1980` **Dijk en
  Waard**; Weesp -> `GM0363` **Amsterdam**; Beemster -> `GM0439` **Purmerend**;
  Rozenburg -> `GM0599` **Rotterdam**) are mapped to their active 2025 successor code
  via `dbt/seeds/municipality_code_history.csv`.
* Pre-merger multi-municipality years are aggregated as an unweighted mean (flagged
  with `has_merged_predecessor_data = TRUE` and `*` in trend legends), while spatial
  *wijk/buurt* joins stay strictly pinned to active 2025 PDOK boundaries so dissolved
  neighbourhoods never create orphan polygons.

---

### 5. Warehouse & Transformation Stack
* **Ingest:** Python 3.12 (`cbsodata` / OData v3 pagination + PDOK WFS 2.0 OGC FES XML
  batch filters), reprojecting `EPSG:28992` (*Amersfoort / RD New*) to `EPSG:4326`
  (`WGS84`) and filtering pure water bodies (`water = 'NEE'`).
* **Storage & Transformation:** PostgreSQL 17 + PostGIS 3.3 (`raw` -> `staging` ->
  `intermediate` -> `marts`), validated by **28 automated `dbt` data tests** and
  **10 `pytest` unit tests** in GitHub Actions CI.
* **Licence & Attribution:** Statistics from **CBS StatLine** and boundaries from
  **PDOK Wijk- en Buurtkaart 2025** are used under **CC-BY 4.0**. Repository code is
  licensed under **AGPL-3.0**.
""")
