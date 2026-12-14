"""Two-level interactive PostGIS choropleth: Municipality -> Wijk -> Buurt."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from app.components.charts import build_choropleth_map  # noqa: E402
from app.components.filters import (  # noqa: E402
    render_sidebar_footer,
    render_sidebar_theme,
    select_single_municipality,
)
from app.data_access import (  # noqa: E402
    get_coverage_summary,
    get_map_layer,
    get_municipalities,
    pick_default_year,
)

st.set_page_config(
    page_title="Affordability Map | NL Housing",
    page_icon="🗺️",
    layout="wide",
)

palette = render_sidebar_theme()
munis_df = get_municipalities()
coverage_df = get_coverage_summary()

st.sidebar.markdown("### Map Controls")
level_label = st.sidebar.radio(
    "Geographic Level",
    options=[
        "Gemeente (120 Municipalities)",
        "Wijk (Districts)",
        "Buurt (Neighbourhoods)",
    ],
    index=2,
)
region_type = level_label.split(" ")[0]

if region_type == "Gemeente":
    metric_options = {
        "Sale Price / Personal Income (x)": ("price_to_income_ratio", "with_price_ratio", False),
        "WOZ / Personal Income (x)": ("woz_to_income_ratio", "with_woz_ratio", False),
        "Average Sale Price (EUR)": ("avg_sale_price_eur", "with_sale_price", True),
        "Average WOZ Valuation (EUR)": ("avg_woz_eur", "with_woz", True),
        "Average Personal Income (EUR)": ("avg_income_recipient_eur", "with_income", True),
    }
else:
    metric_options = {
        "WOZ / Personal Income (x)": ("woz_to_income_ratio", "with_woz_ratio", False),
        "Average WOZ Valuation (EUR)": ("avg_woz_eur", "with_woz", True),
        "Average Personal Income (EUR)": ("avg_income_recipient_eur", "with_income", True),
    }

metric_label = st.sidebar.selectbox("Colour Metric", options=list(metric_options.keys()))
metric_col, coverage_col, is_currency = metric_options[metric_label]

recommended_year = pick_default_year(coverage_df, region_type, coverage_col)
avail_years = sorted(
    coverage_df.loc[coverage_df["region_type"] == region_type, "stat_year"].astype(int).tolist(),
    reverse=True,
)
rec_idx = avail_years.index(recommended_year) if recommended_year in avail_years else 0

selected_year = st.sidebar.selectbox(
    "Year",
    options=avail_years,
    index=rec_idx,
    key=f"map_year_{region_type}_{metric_col}",
)

selected_muni: str | None = None
if region_type != "Gemeente":
    options = ["GM0599", "__ALL__", *[c for c in munis_df["municipality_code"] if c != "GM0599"]]
    name_map = dict(zip(munis_df["municipality_code"], munis_df["municipality_name"], strict=False))
    chosen_scope = st.sidebar.selectbox(
        "Municipality Focus",
        options=options,
        index=0,
        format_func=lambda c: (
            "All 120 Randstad municipalities" if c == "__ALL__" else f"{name_map.get(c, c)} ({c})"
        ),
    )
    selected_muni = None if chosen_scope == "__ALL__" else chosen_scope
else:
    _ = select_single_municipality  # keep helper import available

render_sidebar_footer()

with st.spinner("Loading PostGIS polygons..."):
    layer_df = get_map_layer(int(selected_year), region_type, selected_muni)

scope_title = (
    "All 120 Randstad Municipalities"
    if selected_muni is None
    else f"{layer_df['municipality_name'].iloc[0]} ({selected_muni})"
    if not layer_df.empty
    else selected_muni
)

st.title(f"{region_type} Map — {scope_title} ({selected_year})")
valid_count = int(layer_df[metric_col].notna().sum())
total_count = len(layer_df)
suppressed_count = total_count - valid_count

st.caption(
    f"Showing **{valid_count:,}** active {region_type.lower()} polygons with `{metric_col}` "
    f"and **{suppressed_count:,}** suppressed/non-residential polygons (grey). "
    "Colour scale clamped to 4th–96th percentiles so extreme enclaves do not wash out contrast."
)

if total_count > 0 and (valid_count / total_count) < 0.35 and selected_year > recommended_year:
    st.warning(
        f"CBS personal income statistics for **{selected_year}** are still incomplete at the "
        f"{region_type.lower()} level ({valid_count:,} of {total_count:,} areas published). "
        f"Switch **Year** to **{recommended_year}** for full ratio coverage, or switch "
        "**Colour Metric** to **Average WOZ Valuation (EUR)**."
    )

fig = build_choropleth_map(
    layer_df,
    metric_col=metric_col,
    colorbar_title=metric_label,
    palette=palette,
    is_currency=is_currency,
    height=650,
)
st.plotly_chart(fig, width="stretch", theme=None)

ranked_areas = layer_df.dropna(subset=[metric_col]).sort_values(metric_col, ascending=False)
if not ranked_areas.empty:
    with st.expander(f"Inspect {region_type} values in current view ({len(ranked_areas):,} rows)"):
        cols = [
            "region_code",
            "region_name",
            "municipality_name",
            "population",
            "avg_woz_eur",
            "avg_income_recipient_eur",
            "woz_to_income_ratio",
        ]
        if region_type == "Gemeente":
            cols.insert(4, "avg_sale_price_eur")
            cols.insert(7, "price_to_income_ratio")
        st.dataframe(ranked_areas[cols], width="stretch", hide_index=True)
