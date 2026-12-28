"""Phase 7 unit tests: ETS selection, holdout backtesting, and national Path B charts."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from analysis.forecast import (
    build_municipal_forecasts,
    evaluate_holdout_backtest,
    fit_ets_series_forecast,
    summarize_backtest_metrics,
)
from app.components.charts import (
    build_convergence_scatter_chart,
    build_indexed_divergence_chart,
    build_trend_line_chart,
)
from app.components.filters import DARK_PALETTE, LIGHT_PALETTE


def test_ets_selects_damped_trend_for_long_sale_price_series() -> None:
    years = pd.Series(range(1995, 2026))
    values = pd.Series(120_000 + np.arange(len(years)) * 11_000, dtype=float)

    fc_df, model_spec, aic = fit_ets_series_forecast(
        years=years,
        values=values,
        target_end_year=2028,
    )

    assert model_spec == "ETS(A,Ad,N)"
    assert np.isfinite(aic)
    assert fc_df["stat_year"].tolist() == [2026, 2027, 2028]
    assert (fc_df["ci_lower_80"] < fc_df["point_forecast"]).all()
    assert (fc_df["point_forecast"] < fc_df["ci_upper_80"]).all()

    widths = (fc_df["ci_upper_80"] - fc_df["ci_lower_80"]).to_numpy()
    assert widths[-1] > widths[0]


def test_ets_selects_local_level_for_short_ratio_series() -> None:
    years = pd.Series([2019, 2020, 2021, 2022, 2023, 2024])
    values = pd.Series([9.4, 9.8, 10.7, 11.1, 10.3, 10.6])

    fc_df, model_spec, _ = fit_ets_series_forecast(
        years=years,
        values=values,
        target_end_year=2028,
    )

    assert model_spec == "ETS(A,N,N)"
    assert fc_df["stat_year"].tolist() == [2025, 2026, 2027, 2028]
    assert (fc_df["ci_lower_80"] < fc_df["point_forecast"]).all()
    assert (fc_df["point_forecast"] < fc_df["ci_upper_80"]).all()


def test_fit_ets_rejects_too_short_series_or_invalid_horizon() -> None:
    with pytest.raises(ValueError, match="at least 3 observations"):
        fit_ets_series_forecast(
            years=pd.Series([2023, 2024]),
            values=pd.Series([10.1, 10.4]),
            target_end_year=2027,
        )

    with pytest.raises(ValueError, match="must exceed last_year"):
        fit_ets_series_forecast(
            years=pd.Series([2021, 2022, 2023, 2024]),
            values=pd.Series([9.8, 10.2, 10.0, 10.3]),
            target_end_year=2024,
        )


def test_build_forecasts_and_holdout_backtest_end_to_end() -> None:
    rows: list[dict[str, object]] = []
    for code, name, base_price, base_ratio in [
        ("GM0599", "Rotterdam", 210_000.0, 9.5),
        ("GM1992", "Voorne aan Zee", 250_000.0, 10.2),
    ]:
        for idx, yr in enumerate(range(2010, 2026)):
            ratio = (base_ratio + 0.15 * (yr - 2019)) if 2019 <= yr <= 2024 else np.nan
            rows.append(
                {
                    "region_code": code,
                    "region_name": name,
                    "municipality_code": code,
                    "stat_year": yr,
                    "avg_sale_price_eur": base_price + idx * 13_000.0,
                    "price_to_income_ratio": ratio,
                }
            )

    history_df = pd.DataFrame(rows)
    fc_out = build_municipal_forecasts(history_df, horizon_years=3)

    price_rows = fc_out[
        (fc_out["region_code"] == "GM0599") & (fc_out["metric_name"] == "avg_sale_price_eur")
    ]
    ratio_rows = fc_out[
        (fc_out["region_code"] == "GM0599") & (fc_out["metric_name"] == "price_to_income_ratio")
    ]
    assert price_rows["stat_year"].tolist() == [2026, 2027, 2028]
    assert (price_rows["model_spec"] == "ETS(A,Ad,N)").all()
    assert ratio_rows["stat_year"].tolist() == [2025, 2026, 2027, 2028]
    assert (ratio_rows["model_spec"] == "ETS(A,N,N)").all()

    bt_df = evaluate_holdout_backtest(history_df, cutoff_year=2022)
    assert len(bt_df) == 6
    assert sorted(bt_df["horizon_years"].unique().tolist()) == [1, 2, 3]
    summary = summarize_backtest_metrics(bt_df)
    assert len(summary) == 4
    assert "ci_80_coverage_pct" in summary.columns


def test_forecast_fan_scissors_and_convergence_charts_support_both_themes() -> None:
    hist_df = pd.DataFrame(
        {
            "region_code": ["GM0599", "GM0599", "GM0599"],
            "region_name": ["Rotterdam", "Rotterdam", "Rotterdam"],
            "municipality_code": ["GM0599", "GM0599", "GM0599"],
            "stat_year": [2019, 2022, 2024],
            "avg_sale_price_eur": [290_000.0, 395_000.0, 420_000.0],
            "avg_income_recipient_eur": [31_000.0, 35_000.0, 39_000.0],
            "price_to_income_ratio": [9.35, 11.29, 10.77],
            "sale_to_woz_ratio": [1.18, 1.31, 1.15],
            "has_merged_predecessor_data": [False, False, False],
        }
    )
    bm_df = pd.DataFrame(
        {
            "stat_year": [2019, 2022, 2024],
            "avg_sale_price_eur": [293_000.0, 411_000.0, 440_000.0],
            "avg_income_recipient_eur": [32_000.0, 36_000.0, 40_500.0],
            "price_to_income_ratio": [9.03, 11.30, 10.74],
            "sale_to_woz_ratio": [1.19, 1.34, 1.17],
        }
    )
    fc_df = pd.DataFrame(
        {
            "region_code": ["GM0599", "GM0599"],
            "region_name": ["Rotterdam", "Rotterdam"],
            "municipality_code": ["GM0599", "GM0599"],
            "metric_name": ["price_to_income_ratio", "price_to_income_ratio"],
            "stat_year": [2025, 2026],
            "point_forecast": [10.85, 10.90],
            "ci_lower_80": [9.90, 9.70],
            "ci_upper_80": [11.80, 12.10],
            "model_spec": ["ETS(A,N,N)", "ETS(A,N,N)"],
        }
    )
    conv_df = pd.DataFrame(
        {
            "municipality_code": ["GM0599", "GM0363", "GM0014", "GM0376"],
            "region_name": ["Rotterdam", "Amsterdam", "Groningen", "Blaricum"],
            "base_price_eur": [290_000.0, 480_000.0, 240_000.0, 780_000.0],
            "end_price_eur": [455_000.0, 650_000.0, 410_000.0, 1_060_000.0],
            "cum_growth_pct": [56.9, 35.4, 70.8, 35.9],
            "price_to_income_ratio": [10.7, 13.4, 9.6, 15.6],
        }
    )

    for pal in (LIGHT_PALETTE, DARK_PALETTE):
        fig_fan = build_trend_line_chart(
            hist_df,
            "price_to_income_ratio",
            "Price / Income (x)",
            palette=pal,
            forecast_df=fc_df,
            benchmark_df=bm_df,
        )
        assert len(fig_fan.data) == 5
        assert any(getattr(tr, "fill", None) == "toself" for tr in fig_fan.data)

        fig_idx = build_indexed_divergence_chart(
            hist_df, base_year=2019, palette=pal, benchmark_df=bm_df
        )
        assert len(fig_idx.data) == 4

        fig_sc, stats = build_convergence_scatter_chart(
            conv_df, 2019, 2025, focal_code="GM0599", palette=pal
        )
        assert len(fig_sc.data) == 3
        assert stats["slope_per_100k"] < 0
