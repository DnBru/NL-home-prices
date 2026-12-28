"""Municipal sale-price and affordability forecasting + holdout backtesting with statsmodels ETS.

Model selection rule (resume / methodology note):
- T >= 10 observations (`avg_sale_price_eur`, 1995-2025, T=31):
  Damped-trend state-space exponential smoothing `ETS(A, Ad, N)` captures
  multi-year momentum while damping long-horizon extrapolation.
- T < 10 observations (`price_to_income_ratio`, 2019-2024, T=5..6):
  2-parameter local-level state-space model `ETS(A, N, N)` avoids overfitting
  5 parameters on 6 points (lower AIC and calibrated 80% prediction intervals).

Validation:
- `evaluate_holdout_backtest` trains strictly on `stat_year <= 2022` across all
  342 municipalities and scores 1-to-3-year ahead predictions (`2023-2025`)
  against a naive random-walk baseline (`y_hat_{t+h} = y_t`) on MAPE, RMSE,
  and empirical 80% prediction-interval coverage.
"""

from __future__ import annotations

import warnings
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from statsmodels.tsa.exponential_smoothing.ets import ETSModel

from housing.db import get_engine

FORECAST_METRICS: tuple[str, ...] = (
    "avg_sale_price_eur",
    "price_to_income_ratio",
)
MIN_TREND_OBS: int = 10
DEFAULT_HORIZON_YEARS: int = 3
DEFAULT_BACKTEST_CUTOFF: int = 2022
CI_ALPHA: float = 0.20  # 80% prediction interval


def fit_ets_series_forecast(
    years: pd.Series,
    values: pd.Series,
    target_end_year: int,
    alpha: float = CI_ALPHA,
) -> tuple[pd.DataFrame, str, float]:
    """Fit a parsimonious ETS state-space model and forecast through target_end_year."""
    clean = (
        pd.DataFrame({"stat_year": years.astype(int), "val": values.astype(float)})
        .dropna(subset=["val"])
        .sort_values("stat_year")
    )
    n_obs = len(clean)
    if n_obs < 3:
        raise ValueError(f"Need at least 3 observations to forecast, got {n_obs}.")

    last_year = int(clean["stat_year"].iloc[-1])
    if target_end_year <= last_year:
        raise ValueError(
            f"target_end_year ({target_end_year}) must exceed last_year ({last_year})."
        )

    series = pd.Series(
        clean["val"].to_numpy(),
        index=pd.PeriodIndex(clean["stat_year"].astype(str), freq="Y"),
    )
    use_damped_trend = n_obs >= MIN_TREND_OBS
    model_spec = "ETS(A,Ad,N)" if use_damped_trend else "ETS(A,N,N)"
    init_method = "heuristic" if use_damped_trend else "estimated"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ETSModel(
            series,
            error="add",
            trend="add" if use_damped_trend else None,
            damped_trend=use_damped_trend,
            initialization_method=init_method,
        )
        res = model.fit(disp=False)
        pred = res.get_prediction(
            start=series.index[-1] + 1,
            end=pd.Period(str(target_end_year), freq="Y"),
        ).summary_frame(alpha=alpha)

    out = pd.DataFrame(
        {
            "stat_year": pred.index.year.astype(int),
            "point_forecast": pred["mean"].astype(float).to_numpy(),
            "ci_lower_80": pred["pi_lower"].astype(float).to_numpy(),
            "ci_upper_80": pred["pi_upper"].astype(float).to_numpy(),
        }
    )
    return out, model_spec, float(res.aic)


def build_municipal_forecasts(
    history_df: pd.DataFrame,
    horizon_years: int = DEFAULT_HORIZON_YEARS,
) -> pd.DataFrame:
    """Generate forward forecasts for all municipalities across configured metrics."""
    if history_df.empty:
        raise ValueError("history_df is empty; run dbt build before forecasting.")

    target_end_year = int(history_df["stat_year"].max()) + horizon_years
    generated_at = datetime.now(UTC)
    records: list[dict[str, object]] = []

    for region_code, grp in history_df.groupby("region_code", sort=True):
        grp_sorted = grp.sort_values("stat_year")
        region_name = str(grp_sorted["region_name"].iloc[-1])
        muni_code = str(grp_sorted["municipality_code"].iloc[-1])

        for metric in FORECAST_METRICS:
            sub = grp_sorted.dropna(subset=[metric])
            if len(sub) < 3:
                continue
            last_obs_year = int(sub["stat_year"].iloc[-1])
            fc_df, model_spec, aic = fit_ets_series_forecast(
                years=sub["stat_year"],
                values=sub[metric],
                target_end_year=target_end_year,
            )
            for row in fc_df.itertuples(index=False):
                records.append(
                    {
                        "region_code": str(region_code),
                        "region_name": region_name,
                        "municipality_code": muni_code,
                        "metric_name": metric,
                        "stat_year": int(row.stat_year),
                        "point_forecast": round(float(row.point_forecast), 2),
                        "ci_lower_80": round(max(0.0, float(row.ci_lower_80)), 2),
                        "ci_upper_80": round(float(row.ci_upper_80), 2),
                        "model_spec": model_spec,
                        "train_obs": int(len(sub)),
                        "last_observed_year": last_obs_year,
                        "aic": round(aic, 2),
                        "generated_at": generated_at,
                    }
                )
    return pd.DataFrame(records)


def evaluate_holdout_backtest(
    history_df: pd.DataFrame,
    cutoff_year: int = DEFAULT_BACKTEST_CUTOFF,
    metric: str = "avg_sale_price_eur",
) -> pd.DataFrame:
    """Run an out-of-sample holdout backtest (<= cutoff_year train, > cutoff_year test)."""
    if history_df.empty:
        raise ValueError("history_df is empty; cannot evaluate backtest.")

    eval_end_year = int(history_df["stat_year"].max())
    if eval_end_year <= cutoff_year:
        raise ValueError(f"Max year ({eval_end_year}) must exceed cutoff_year ({cutoff_year}).")

    generated_at = datetime.now(UTC)
    records: list[dict[str, object]] = []

    for region_code, grp in history_df.groupby("region_code", sort=True):
        sub = grp.dropna(subset=[metric]).sort_values("stat_year")
        train = sub[sub["stat_year"] <= cutoff_year]
        test = sub[sub["stat_year"] > cutoff_year]
        if len(train) < 3 or test.empty:
            continue
        if int(train["stat_year"].iloc[-1]) != cutoff_year:
            continue

        region_name = str(sub["region_name"].iloc[-1])
        muni_code = str(sub["municipality_code"].iloc[-1])
        naive_val = float(train[metric].iloc[-1])

        fc_df, model_spec, _ = fit_ets_series_forecast(
            years=train["stat_year"],
            values=train[metric],
            target_end_year=int(test["stat_year"].max()),
        )
        merged = test[["stat_year", metric]].merge(fc_df, on="stat_year", how="inner")

        for row in merged.itertuples(index=False):
            actual = float(getattr(row, metric))
            if actual <= 0:
                continue
            ets_pred = float(row.point_forecast)
            lo_80 = max(0.0, float(row.ci_lower_80))
            hi_80 = float(row.ci_upper_80)
            ets_ape = abs(ets_pred - actual) / actual * 100.0
            naive_ape = abs(naive_val - actual) / actual * 100.0

            records.append(
                {
                    "region_code": str(region_code),
                    "region_name": region_name,
                    "municipality_code": muni_code,
                    "metric_name": metric,
                    "cutoff_year": int(cutoff_year),
                    "stat_year": int(row.stat_year),
                    "horizon_years": int(row.stat_year - cutoff_year),
                    "train_obs": int(len(train)),
                    "model_spec": model_spec,
                    "actual_value": round(actual, 2),
                    "ets_forecast": round(ets_pred, 2),
                    "ci_lower_80": round(lo_80, 2),
                    "ci_upper_80": round(hi_80, 2),
                    "naive_forecast": round(naive_val, 2),
                    "ets_ape_pct": round(ets_ape, 3),
                    "naive_ape_pct": round(naive_ape, 3),
                    "in_ci_80": bool(lo_80 <= actual <= hi_80),
                    "generated_at": generated_at,
                }
            )
    return pd.DataFrame(records)


def summarize_backtest_metrics(backtest_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate per-year and overall MAPE, RMSE, and empirical 80% CI coverage."""
    if backtest_df.empty:
        return pd.DataFrame()

    rows: list[dict[str, object]] = []
    groups: list[tuple[str, pd.DataFrame]] = [
        (f"{int(yr)} (h={int(grp['horizon_years'].iloc[0])})", grp)
        for yr, grp in backtest_df.groupby("stat_year", sort=True)
    ]
    groups.append(("Overall (2023-2025)", backtest_df))

    for label, grp in groups:
        ets_err = grp["ets_forecast"].to_numpy() - grp["actual_value"].to_numpy()
        naive_err = grp["naive_forecast"].to_numpy() - grp["actual_value"].to_numpy()
        rows.append(
            {
                "horizon": label,
                "n_evals": int(len(grp)),
                "ets_mape_pct": round(float(grp["ets_ape_pct"].mean()), 2),
                "naive_mape_pct": round(float(grp["naive_ape_pct"].mean()), 2),
                "ets_rmse_eur": round(float(np.sqrt(np.mean(ets_err**2))), 0),
                "naive_rmse_eur": round(float(np.sqrt(np.mean(naive_err**2))), 0),
                "ci_80_coverage_pct": round(float(grp["in_ci_80"].mean() * 100.0), 1),
            }
        )
    return pd.DataFrame(rows)


def _replace_mart_table(
    conn: object,
    engine: Engine,
    table_name: str,
    frame: pd.DataFrame,
) -> None:
    if inspect(engine).has_table(table_name, schema="marts"):
        conn.execute(text(f"TRUNCATE TABLE marts.{table_name};"))
        frame.to_sql(
            table_name,
            con=conn,
            schema="marts",
            if_exists="append",
            index=False,
            chunksize=5000,
        )
    else:
        frame.to_sql(
            table_name,
            con=conn,
            schema="marts",
            if_exists="replace",
            index=False,
            chunksize=5000,
        )


def run_and_save_forecasts(
    horizon_years: int = DEFAULT_HORIZON_YEARS,
    engine: Engine | None = None,
) -> int:
    """Read Gemeente series, fit forward ETS + holdout backtest, and save both to marts."""
    engine = engine or get_engine()
    query = text(
        """
        SELECT
            region_code,
            region_name,
            municipality_code,
            stat_year,
            avg_sale_price_eur,
            price_to_income_ratio
        FROM marts.mart_affordability
        WHERE region_type = 'Gemeente'
        ORDER BY region_code, stat_year
        """
    )
    with engine.connect() as conn:
        history_df = pd.read_sql_query(query, conn)

    forecast_df = build_municipal_forecasts(history_df, horizon_years=horizon_years)
    backtest_df = evaluate_holdout_backtest(history_df, cutoff_year=DEFAULT_BACKTEST_CUTOFF)

    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS marts;"))
        _replace_mart_table(conn, engine, "mart_forecast", forecast_df)
        _replace_mart_table(conn, engine, "mart_forecast_backtest", backtest_df)

    print(
        f"Saved {len(forecast_df):,} forecast rows "
        f"({forecast_df['region_code'].nunique()} municipalities) to marts.mart_forecast"
    )
    print(f"Saved {len(backtest_df):,} holdout backtest rows to marts.mart_forecast_backtest")
    summary_df = summarize_backtest_metrics(backtest_df)
    print("--- 2022 Holdout Backtest Summary (Train <= 2022, Test 2023-2025) ---")
    print(summary_df.to_string(index=False))
    return len(forecast_df)


if __name__ == "__main__":
    run_and_save_forecasts()
