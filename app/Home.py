"""Streamlit multipage entrypoint: National & Focal Municipality Overview."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.charts import (  # noqa: E402
    build_convergence_scatter_chart,
    build_extremes_bar_chart,
)
from app.components.filters import (  # noqa: E402
    render_sidebar_footer,
    render_sidebar_theme,
    select_single_municipality,
)
from app.data_access import (  # noqa: E402
    get_coverage_summary,
    get_municipal_snapshot,
    get_municipalities,
    get_price_convergence,
    pick_default_year,
)

st.set_page_config(
    page_title="NL Housing Affordability",
    page_icon="🏠",
    layout="wide",
)

palette = render_sidebar_theme()
munis_df = get_municipalities()
coverage_df = get_coverage_summary()
default_year = pick_default_year(coverage_df, "Gemeente", "with_price_ratio")
avail_years = sorted(
    coverage_df.loc[coverage_df["region_type"] == "Gemeente", "stat_year"].astype(int).tolist(),
    reverse=True,
)
year_idx = avail_years.index(default_year) if default_year in avail_years else 0

st.sidebar.markdown("### Overview Filters")
selected_year = st.sidebar.selectbox("Snapshot Year", options=avail_years, index=year_idx)
focal_code = select_single_municipality(
    munis_df, default_code="GM0599", label="Spotlight Municipality"
)
render_sidebar_footer()

snapshot_df = get_municipal_snapshot(int(selected_year))
focal_rows = snapshot_df[snapshot_df["municipality_code"] == focal_code]
focal = focal_rows.iloc[0] if not focal_rows.empty else snapshot_df.iloc[0]

st.title("Dutch Housing Affordability Explorer")
st.caption(
    f"Tracking **all {len(munis_df)} Dutch municipalities** across 12 provinces "
    "— combining 31-year CBS StatLine resale transactions (1995–2025), "
    "*Kerncijfers* neighbourhood WOZ & personal incomes (~14,700 *buurten*), "
    "PostGIS boundaries, and `statsmodels` ETS forecasts."
)

valid_ratios = snapshot_df["price_to_income_ratio"].dropna()
median_ratio = float(valid_ratios.median()) if not valid_ratios.empty else None

st.subheader(f"Spotlight: {focal['region_name']} ({selected_year})")
col1, col2, col3, col4 = st.columns(4)
with col1:
    ratio_val = focal["price_to_income_ratio"]
    delta_txt = (
        f"{float(ratio_val) - median_ratio:+.2f}x vs national median"
        if pd.notna(ratio_val) and median_ratio is not None
        else None
    )
    st.metric(
        "Sale Price / Personal Income",
        f"{float(ratio_val):.2f}x" if pd.notna(ratio_val) else "Pending CBS income",
        delta=delta_txt,
        delta_color="inverse",
    )
with col2:
    price_val = focal["avg_sale_price_eur"]
    yoy_val = focal["yoy_price_pct"]
    st.metric(
        "Average Sale Price",
        f"EUR {float(price_val):,.0f}" if pd.notna(price_val) else "N/A",
        delta=f"{float(yoy_val):+.1f}% YoY" if pd.notna(yoy_val) else None,
        delta_color="inverse",
    )
with col3:
    inc_val = focal["avg_income_recipient_eur"]
    st.metric(
        "Avg Personal Income (Recipient)",
        f"EUR {float(inc_val):,.0f}" if pd.notna(inc_val) else "Pending CBS release",
    )
with col4:
    woz_ratio = focal["woz_to_income_ratio"]
    woz_val = focal["avg_woz_eur"]
    st.metric(
        "WOZ / Personal Income",
        f"{float(woz_ratio):.2f}x" if pd.notna(woz_ratio) else "Pending CBS income",
        delta=f"Avg WOZ EUR {float(woz_val):,.0f}" if pd.notna(woz_val) else None,
        delta_color="off",
    )

ranked = snapshot_df.dropna(subset=["price_to_income_ratio"]).copy()
if ranked.empty:
    st.info(
        f"CBS personal income statistics for **{selected_year}** have not been published "
        f"yet. Switch **Snapshot Year** in the sidebar to **{default_year}** to compare "
        "municipal price-to-income rankings, or explore 2025 sale prices & WOZ on the Map page."
    )
else:
    st.divider()
    st.subheader(
        f"National Affordability Extremes ({selected_year} — "
        f"Median {median_ratio:.2f}x across {len(ranked)} municipalities)"
    )
    left, right = st.columns(2)
    with left:
        top10 = ranked.nlargest(10, "price_to_income_ratio")
        st.plotly_chart(
            build_extremes_bar_chart(
                top10,
                "price_to_income_ratio",
                "10 Least Affordable Municipalities (Highest Ratio)",
                "#e05a47",
                palette=palette,
            ),
            width="stretch",
            theme=None,
        )
    with right:
        bot10 = ranked.nsmallest(10, "price_to_income_ratio")
        st.plotly_chart(
            build_extremes_bar_chart(
                bot10,
                "price_to_income_ratio",
                "10 Most Affordable Municipalities (Lowest Ratio)",
                "#2a9d8f",
                palette=palette,
            ),
            width="stretch",
            theme=None,
        )

max_avail_year = int(max(avail_years))
conv_df = get_price_convergence(
    base_year=2019, end_year=max_avail_year, ratio_year=int(default_year)
)
if not conv_df.empty:
    st.divider()
    st.subheader(f"Regional Price Convergence (“Ripple / Catch-Up Effect”, 2019–{max_avail_year})")
    conv_fig, conv_stats = build_convergence_scatter_chart(
        conv_df,
        base_year=2019,
        end_year=max_avail_year,
        focal_code=focal_code,
        palette=palette,
    )
    st.plotly_chart(conv_fig, width="stretch", theme=None)
    direction = (
        "Negative OLS slope confirms **regional percentage catch-up**: lower-priced "
        "peripheral and commuter municipalities appreciated faster in percentage terms "
        "than already-expensive Randstad enclaves"
        if conv_stats["slope_per_100k"] < 0
        else "Positive OLS slope indicates **price divergence**: higher-priced "
        "municipalities compounded faster in percentage terms"
    )
    st.caption(
        f"**Cross-sectional finding ($n = {int(conv_stats['n'])}$ municipalities):** "
        f"National median cumulative resale growth was **{conv_stats['median_growth_pct']:+.1f}%** "
        f"(2019–{max_avail_year}). {direction} "
        f"(**{conv_stats['slope_per_100k']:+.2f} percentage points** per EUR 100k higher "
        f"2019 baseline price; Pearson $r = {conv_stats['pearson_r']:+.2f}$, "
        f"$R^2 = {conv_stats['r_squared']:.2f}$)."
    )

st.divider()
with st.expander(f"Browse all {len(snapshot_df)} municipalities ({selected_year})", expanded=False):
    display_df = snapshot_df[
        [
            "municipality_code",
            "region_name",
            "population",
            "avg_sale_price_eur",
            "avg_woz_eur",
            "avg_income_recipient_eur",
            "price_to_income_ratio",
            "woz_to_income_ratio",
            "sale_to_woz_ratio",
            "yoy_price_pct",
        ]
    ].sort_values("price_to_income_ratio", ascending=False, na_position="last")
    st.dataframe(display_df, width="stretch", hide_index=True)
