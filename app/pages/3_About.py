"""Methodology, caveats, pipeline architecture, and CC-BY 4.0 / MIT attribution."""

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
    page_icon="ℹ️",
    layout="wide",
)

render_sidebar_theme()
render_sidebar_footer()

st.title("Methodology, Data Caveats & Pipeline Architecture")

st.markdown(
    r"""
### 1. Two-Level Affordability Metric

Dutch public statistics report realized transaction prices and tax valuations at
different geographic resolutions. Rather than interpolating missing neighbourhood
sales, this dashboard uses a transparent two-level metric across the entire country:

* **Municipality Level (`Gemeente`, 342 active municipalities, 1995–2025):** Realized
  average purchase price of existing owner-occupied dwellings (`CBS 83625NED`) divided
  by average personal income (`price_to_income_ratio`).
* **District & Neighbourhood Level (`Wijk` ~3,400 & `Buurt` ~14,700, 2019–2025):**
  Average municipal property tax valuation (`GemiddeldeWOZWaardeVanWoningen` from
  annual CBS *Kerncijfers wijken en buurten* tables) divided by average personal
  income (`woz_to_income_ratio`). Official WOZ valuations reference January 1 of the
  prior calendar year and therefore trail fast-moving market transactions by ~12 months.

---

### 2. Personal vs. Household Income Caveat

In CBS *Kerncijfers wijken en buurten*, the most consistently populated income
denominator across small neighbourhoods is **average personal income per income
recipient** (`GemiddeldInkomenPerInkomensontvanger`, converted from CBS thousands of
EUR to exact EUR).

* **Interpretation:** A `12.0x` price-to-personal-income ratio represents the multiple
  for a **single average income recipient** — not a dual-earner household. For a
  two-income household, the equivalent household ratio is typically `6.0x–8.0x`.
* Because the same denominator is used across all 342 municipalities and ~14,700
  *buurten*, cross-regional and year-over-year comparisons remain consistent.

---

### 3. CBS Tax Lag & Privacy Suppression

* **18-Month Income Publication Lag:** Municipal property registers publish WOZ
  valuations early each year (giving broad neighbourhood WOZ coverage through **2025**),
  whereas CBS derives personal income from finalized *Belastingdienst* tax returns
  (~18 months later). Even in finalized years, CBS suppresses municipal income for the
  three smallest Dutch municipalities (<2,000 inhabitants: *Schiermonnikoog*,
  *Vlieland*, *Rozendaal*).
* **Small-Cell Suppression:** CBS suppresses income and WOZ values in industrial
  zones, ports, parks, and low-population *buurten* to protect resident privacy.
  Suppressed polygons are rendered in translucent grey rather than dropped so municipal
  geography stays intact.

---

### 4. National Municipal Merger Harmonisation (386 Abolished Codes)

Between 1995 and 2025, 386 Dutch `GM` codes in `83625NED` were dissolved through
mergers (`Opgeheven`) or code-changing renames (`Naamswijziging`), including multi-step
chains ($A \rightarrow B \rightarrow C$, such as *Aardenburg* $\rightarrow$
*Sluis-Aardenburg* $\rightarrow$ *Sluis*).

* **Graph-Resolved Lineage (`dbt/seeds/municipality_code_history.csv`):** All 386
  abolished codes are resolved to their active 2025 successor via CBS `70739ned`
  (*Gebieden; overzicht vanaf 1830*), selecting the primary successor by dwellings
  transferred (`woningen`) when a municipality split.
* **Historical Stitching:** Pre-merger sale prices (`int_region_codes_harmonised`) and
  population-weighted pre-merger municipal *Kerncijfers* (`mart_affordability`) map
  cleanly onto today's 342 municipalities (flagged with `*`), while *wijk/buurt*
  spatial joins remain pinned strictly to active 2025 PDOK boundaries.

---

### 5. Time-Series Forecasting (`statsmodels` State-Space ETS)

The `analysis/forecast.py` module fits annual state-space Exponential Smoothing models
per municipality and persists projections + 80% prediction intervals to
`marts.mart_forecast`:

* **Sale Prices ($T = 31$, 1995–2025) $\rightarrow$ `ETS(A,Ad,N)`:** Additive damped
  trend captures multi-year momentum while damping long-horizon extrapolation.
* **Price-to-Income Ratios ($T = 5\text{–}6$, 2019–2024) $\rightarrow$ `ETS(A,N,N)`:**
  Parsimonious 2-parameter local-level state-space specification avoids overfitting a
  5-parameter trend model on 6 annual points (yielding lower AIC and calibrated 80%
  intervals).
* **Out-of-Sample Holdout Backtest (`marts.mart_forecast_backtest`):** Holding out
  **2023–2025** across all 342 municipalities ($\text{train} \le 2022$) benchmarks
  `ETS(A,Ad,N)` against a Naive Random Walk ($\hat{y}_{t+h} = y_t$) on MAPE, RMSE,
  and empirical 80% interval coverage — empirically demonstrating how the
  2022–2023 ECB interest-rate regime shift compressed 1-step interval coverage
  (`16.4%`) before recovering to `47.1%` by `2025 (h=3)`.
* **Structural Caveat:** Univariate statistical extrapolations do not incorporate
  ECB/mortgage interest rate shifts, fiscal policy changes (*hypotheekrenteaftrek*),
  or local housing construction permits.

---

### 6. Warehouse, CI/CD & Licensing

* **Ingest & Storage:** Python 3.12 (`cbsodata` / OData v3 + PDOK WFS 2.0) loading
  into cloud PostgreSQL 17 + PostGIS 3.3 (`raw` $\rightarrow$ `staging` $\rightarrow$
  `intermediate` $\rightarrow$ `marts`), refreshed twice weekly via GitHub Actions.
* **Licence & Attribution:** Statistics from **CBS StatLine** and boundaries from
  **PDOK Wijk- en Buurtkaart 2025** are used under **CC-BY 4.0**. Repository source
  code is licensed under the **MIT License**.
"""
)
