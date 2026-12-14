"""1995-2025 historical sale price, YoY cycle, and affordability trend explorer."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from app.components.charts import build_trend_line_chart  # noqa: E402
from app.components.filters import (  # noqa: E402
    render_sidebar_footer,
    render_sidebar_theme,
)
from app.data_access import get_municipal_trends, get_municipalities  # noqa: E402

st.set_page_config(
    page_title="Historical Trends | NL Housing",
    page_icon="\U0001f4c8",
    layout="wide",
)

palette = render_sidebar_theme()
munis_df = get_municipalities()
name_lookup = dict(zip(munis_df["municipality_code"], munis_df["municipality_name"], strict=False))
all_codes = list(munis_df["municipality_code"])

preferred_defaults = ["GM0599", "GM0363", "GM0344", "GM0518", "GM1992"]
default_codes = [c for c in preferred_defaults if c in all_codes] or all_codes[:3]

st.sidebar.markdown("### Trend Controls")
selected_codes = st.sidebar.multiselect(
    "Compare Municipalities",
    options=all_codes,
    default=default_codes,
    format_func=lambda c: f"{name_lookup.get(c, c)} ({c})",
)

year_min, year_max = st.sidebar.slider(
    "Year Window",
    min_value=1995,
    max_value=2025,
    value=(1995, 2025),
)
render_sidebar_footer()

st.title("Historical Housing & Affordability Trends (1995-2025)")
st.caption(
    "Compare 31-year CBS `83625NED` resale price trajectories (including 2008-2013 "
    "drawdown, 2016-2022 low-rate surge, and 2024-2025 rebound) alongside post-2019 "
    "price-to-income ratios."
)

if not selected_codes:
    st.info("Select at least one municipality in the sidebar to plot historical trends.")
    st.stop()

trends_df = get_municipal_trends(tuple(selected_codes))
window_df = trends_df[
    (trends_df["stat_year"] >= year_min) & (trends_df["stat_year"] <= year_max)
].copy()

tab_price, tab_ratio, tab_yoy = st.tabs(
    [
        "Average Sale Price (EUR, 1995-2025)",
        "Sale Price / Personal Income (x, 2019+)",
        "YoY Sale Price Change (%, 1996-2025)",
    ]
)

with tab_price:
    st.plotly_chart(
        build_trend_line_chart(
            window_df,
            metric_col="avg_sale_price_eur",
            y_title="Average Sale Price (EUR)",
            palette=palette,
            is_currency=True,
        ),
        width="stretch",
        theme=None,
    )

with tab_ratio:
    ratio_df = window_df[window_df["price_to_income_ratio"].notna()]
    if ratio_df.empty:
        st.info(
            "Price-to-income ratios combine `83625NED` prices with CBS *Kerncijfers* "
            "incomes (available from **2019** onward). Expand the Year Window to include 2019-2024."
        )
    else:
        st.plotly_chart(
            build_trend_line_chart(
                ratio_df,
                metric_col="price_to_income_ratio",
                y_title="Sale Price / Personal Income (x)",
                palette=palette,
            ),
            width="stretch",
            theme=None,
        )

with tab_yoy:
    st.plotly_chart(
        build_trend_line_chart(
            window_df,
            metric_col="yoy_price_pct",
            y_title="YoY Sale Price Change (%)",
            palette=palette,
            is_percent=True,
        ),
        width="stretch",
        theme=None,
    )

stitched_munis = (
    window_df.loc[window_df["has_merged_predecessor_data"].fillna(False), "region_name"]
    .drop_duplicates()
    .tolist()
)
if stitched_munis:
    st.caption(
        "**`*` Merger-stitched series:** "
        + ", ".join(sorted(stitched_munis))
        + " includes harmonised pre-merger sale prices from dissolved predecessor "
        "municipalities via `dbt/seeds/municipality_code_history.csv` (unweighted mean "
        "prior to the official CBS merger year)."
    )

st.divider()
col_dl, _ = st.columns([1, 3])
with col_dl:
    st.download_button(
        label="Download selected series (CSV)",
        data=window_df.to_csv(index=False).encode("utf-8"),
        file_name="nl_housing_trends_filtered.csv",
        mime="text/csv",
    )

with st.expander(f"Inspect underlying time-series rows ({len(window_df):,} rows)"):
    st.dataframe(window_df, width="stretch", hide_index=True)
