"""1995-2025 historical sale price, YoY cycle, affordability trends, and ETS forecasts."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from analysis.forecast import summarize_backtest_metrics  # noqa: E402
from app.components.charts import (  # noqa: E402
    build_indexed_divergence_chart,
    build_trend_line_chart,
)
from app.components.filters import (  # noqa: E402
    render_sidebar_footer,
    render_sidebar_theme,
)
from app.data_access import (  # noqa: E402
    get_backtest_results,
    get_municipal_forecasts,
    get_municipal_trends,
    get_municipalities,
    get_national_median_trends,
)

st.set_page_config(
    page_title="Trends & Forecast | NL Housing",
    page_icon="📈",
    layout="wide",
)

palette = render_sidebar_theme()

munis_df = get_municipalities()
name_lookup = dict(
    zip(
        munis_df["municipality_code"],
        munis_df["municipality_name"],
        strict=False,
    )
)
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
    "Historical Year Window",
    min_value=1995,
    max_value=2025,
    value=(1995, 2025),
)
show_nl_median = st.sidebar.toggle(
    "Show NL Median Benchmark (342 gemeenten)",
    value=True,
    help="Overlay the annual median across all 342 active Dutch municipalities.",
)
show_forecast = st.sidebar.toggle(
    "Show ETS Forecast (through 2028, 80% CI)",
    value=True,
    help="Overlay statsmodels state-space ETS projections and 80% prediction intervals.",
)
render_sidebar_footer()

st.title("Historical Housing Trends & 2026–2028 ETS Forecasts")
st.caption(
    "Compare 31-year CBS `83625NED` resale price trajectories (1995–2025), post-2019 "
    "price-to-income ratios, indexed price-vs-income divergence (`2019 = 100`), and "
    "sale-to-WOZ market premiums across all 342 Dutch municipalities — benchmarked "
    "against the national median and `statsmodels` 80% CI ETS projections."
)

if not selected_codes:
    st.info("Select at least one municipality in the sidebar to plot historical trends.")
    st.stop()

trends_df = get_municipal_trends(tuple(selected_codes))
window_df = trends_df[
    (trends_df["stat_year"] >= year_min) & (trends_df["stat_year"] <= year_max)
].copy()

nl_median_df = get_national_median_trends() if show_nl_median else None
if nl_median_df is not None:
    nl_median_df = nl_median_df[
        (nl_median_df["stat_year"] >= year_min) & (nl_median_df["stat_year"] <= year_max)
    ].copy()

forecast_df = (
    get_municipal_forecasts(tuple(selected_codes)) if show_forecast and year_max >= 2024 else None
)

tab_price, tab_ratio, tab_index, tab_woz_gap, tab_yoy = st.tabs(
    [
        "Sale Price (EUR + Forecast)",
        "Price / Income (x + Forecast)",
        "Price vs. Income Index (2019 = 100)",
        "Sale Price / WOZ (x, 2019–2025)",
        "YoY Price Change (%, 1996–2025)",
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
            forecast_df=forecast_df,
            benchmark_df=nl_median_df,
        ),
        width="stretch",
        theme=None,
    )

with tab_ratio:
    ratio_df = window_df[window_df["price_to_income_ratio"].notna()]
    if ratio_df.empty:
        st.info(
            "Price-to-income ratios combine `83625NED` prices with CBS *Kerncijfers* "
            "incomes (available from **2019** onward). Expand the Year Window to "
            "include 2019–2024."
        )
    else:
        st.plotly_chart(
            build_trend_line_chart(
                ratio_df,
                metric_col="price_to_income_ratio",
                y_title="Sale Price / Personal Income (x)",
                palette=palette,
                forecast_df=forecast_df,
                benchmark_df=nl_median_df,
            ),
            width="stretch",
            theme=None,
        )

with tab_index:
    if year_max < 2019:
        st.info(
            "The Price vs. Income divergence index anchors at **2019 = 100** (first "
            "common year of harmonised *Kerncijfers* personal income). Expand the Year "
            "Window to include 2019–2025."
        )
    else:
        st.plotly_chart(
            build_indexed_divergence_chart(
                trends_df[trends_df["stat_year"] <= year_max],
                base_year=2019,
                palette=palette,
                benchmark_df=(get_national_median_trends() if show_nl_median else None),
            ),
            width="stretch",
            theme=None,
        )
        st.caption(
            "**How to read the scissors chart:** Solid lines track cumulative house-price "
            "growth (`2019 = 100`, through 2025) while same-colour dotted lines track "
            "nominal personal income growth (`2019 = 100`, through 2024). A widening "
            "vertical gap between a municipality's solid and dotted curves directly "
            "drives worsening price-to-income affordability."
        )

with tab_woz_gap:
    woz_gap_df = window_df[window_df["sale_to_woz_ratio"].notna()]
    if woz_gap_df.empty:
        st.info(
            "Sale-Price-to-WOZ ratios require overlapping `83625NED` sale prices and "
            "*Kerncijfers* WOZ valuations (**2019–2025**). Expand the Year Window."
        )
    else:
        st.plotly_chart(
            build_trend_line_chart(
                woz_gap_df,
                metric_col="sale_to_woz_ratio",
                y_title="Sale Price / WOZ Valuation (x)",
                palette=palette,
                benchmark_df=nl_median_df,
                parity_line=1.0,
            ),
            width="stretch",
            theme=None,
        )
        st.caption(
            r"**Why Sale Price / WOZ measures market momentum:** Statutory Dutch WOZ tax "
            r"assessments in year $t$ reflect a lagged **January 1 of year $t - 1$** "
            r"valuation reference date (*waardepeildatum*). Ratios well above `1.00x` "
            r"signal fast-rising spot prices outrunning lagged tax valuations "
            r"(2021–2022 and 2024–2025), whereas compression toward `1.00x` captures "
            r"the 2023 interest-rate cooling."
        )

with tab_yoy:
    st.plotly_chart(
        build_trend_line_chart(
            window_df,
            metric_col="yoy_price_pct",
            y_title="YoY Sale Price Change (%)",
            palette=palette,
            is_percent=True,
            benchmark_df=nl_median_df,
            parity_line=0.0,
        ),
        width="stretch",
        theme=None,
    )

if show_forecast and forecast_df is not None and not forecast_df.empty:
    st.caption(
        r"**Forecast methodology & caveat:** Sale prices ($T = 31$, 1995–2025) use "
        r"damped-trend `ETS(A,Ad,N)` so recent rebounds do not extrapolate exponentially; "
        r"short ratio series ($T = 5\text{–}6$, 2019–2024) use parsimonious 2-parameter "
        r"local-level `ETS(A,N,N)` to avoid small-sample overfitting. Univariate bands "
        r"reflect historical volatility and do not condition on ECB mortgage rates or "
        r"new construction supply."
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
        + " includes harmonised pre-merger data from dissolved predecessor municipalities "
        "via CBS `70739ned` lineage (`dbt/seeds/municipality_code_history.csv`)."
    )

st.divider()
col_dl, _ = st.columns([1, 3])
with col_dl:
    st.download_button(
        label="Download selected historical series (CSV)",
        data=window_df.to_csv(index=False).encode("utf-8"),
        file_name="nl_housing_trends_filtered.csv",
        mime="text/csv",
    )

all_backtest_df = get_backtest_results()
if not all_backtest_df.empty:
    with st.expander(
        "Out-of-Sample Model Validation (2022 Holdout → 2023–2025 Rate-Shock Backtest)",
        expanded=False,
    ):
        st.markdown(
            r"To audit forecast accuracy and uncertainty calibration, `ETS(A,Ad,N)` was "
            r"trained strictly on **1995–2022** data across all **342 municipalities** "
            r"and evaluated out-of-sample on **2023–2025** against a **Naive Random-Walk "
            r"baseline** ($\hat{y}_{2022+h} = y_{2022}$):"
        )
        summary_bt = summarize_backtest_metrics(all_backtest_df).rename(
            columns={
                "horizon": "Evaluation Horizon",
                "n_evals": "Municipalities (N)",
                "ets_mape_pct": "ETS MAPE (%)",
                "naive_mape_pct": "Naive MAPE (%)",
                "ets_rmse_eur": "ETS RMSE (EUR)",
                "naive_rmse_eur": "Naive RMSE (EUR)",
                "ci_80_coverage_pct": "Empirical 80% CI Coverage (%)",
            }
        )
        st.dataframe(summary_bt, width="stretch", hide_index=True)
        st.caption(
            "**Regime-break takeaway:** Training ended at the 2022 ultra-low-interest-rate "
            "peak right before ECB rate hikes temporarily cooled 2023 Dutch prices. "
            "Extrapolating 2020–2022 momentum caused `ETS(A,Ad,N)` to overshoot in "
            "`2023 (h=1)` (`16.4%` empirical 80% CI coverage vs. `80%` nominal). As "
            "structural price growth resumed in `2024–2025`, Naive error nearly tripled "
            "(`4.67%` → `12.20%` MAPE) while `ETS` 80% interval coverage rebounded "
            "nearly 3× to `47.1%` — illustrating why univariate confidence fans "
            "represent *within-regime* volatility rather than macro rate-shock scenarios."
        )
        sel_bt = all_backtest_df[all_backtest_df["municipality_code"].isin(selected_codes)]
        if not sel_bt.empty:
            st.markdown(
                "**Selected Municipalities — Holdout Predictions vs. Realized CBS Prices:**"
            )
            st.dataframe(
                sel_bt[
                    [
                        "region_name",
                        "stat_year",
                        "actual_value",
                        "ets_forecast",
                        "ci_lower_80",
                        "ci_upper_80",
                        "naive_forecast",
                        "ets_ape_pct",
                        "naive_ape_pct",
                        "in_ci_80",
                    ]
                ],
                width="stretch",
                hide_index=True,
            )

if forecast_df is not None and not forecast_df.empty:
    with st.expander(f"Inspect 2025–2028 ETS forecast table ({len(forecast_df):,} rows)"):
        st.dataframe(forecast_df, width="stretch", hide_index=True)

with st.expander(f"Inspect underlying historical rows ({len(window_df):,} rows)"):
    st.dataframe(window_df, width="stretch", hide_index=True)
