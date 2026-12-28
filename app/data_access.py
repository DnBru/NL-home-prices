"""Cached database query layer for the Streamlit multipage dashboard.

All SQL lives here so UI pages only consume clean pandas DataFrames.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path and SRC_DIR.exists():
    sys.path.insert(0, str(SRC_DIR))


def _normalize_sqlalchemy_url(url: str) -> str:
    """Ensure SQLAlchemy uses psycopg v3 even when given a plain Postgres URI."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return cleaned.replace("postgres://", "postgresql+psycopg://", 1)
    if cleaned.startswith("postgresql://"):
        return cleaned.replace("postgresql://", "postgresql+psycopg://", 1)
    return cleaned


def _resolve_database_url() -> str:
    """Resolve DATABASE_URL from env, .env settings, or Streamlit Cloud secrets."""
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return _normalize_sqlalchemy_url(env_url)
    try:
        from housing.settings import get_settings

        return get_settings().sqlalchemy_database_url
    except Exception:
        pass
    try:
        if "DATABASE_URL" in st.secrets:
            return _normalize_sqlalchemy_url(str(st.secrets["DATABASE_URL"]))
    except Exception:
        pass
    raise RuntimeError(
        "DATABASE_URL not configured. Set it in .env locally or in Streamlit Cloud Secrets."
    )


@st.cache_resource(show_spinner=False)
def get_db_engine() -> Engine:
    """Return a singleton SQLAlchemy engine pooled across Streamlit reruns."""
    return create_engine(_resolve_database_url(), pool_pre_ping=True)


@st.cache_data(ttl=3600, show_spinner=False)
def get_municipalities() -> pd.DataFrame:
    """Return active municipalities (code + display name) sorted alphabetically."""
    query = text("""
        SELECT DISTINCT ON (municipality_code)
            municipality_code,
            region_name AS municipality_name
        FROM marts.mart_affordability
        WHERE region_type = 'Gemeente'
        ORDER BY municipality_code, stat_year DESC
    """)
    with get_db_engine().connect() as conn:
        df = pd.read_sql_query(query, conn)
    return df.sort_values("municipality_name").reset_index(drop=True)


@st.cache_data(ttl=3600, show_spinner=False)
def get_coverage_summary() -> pd.DataFrame:
    """Return per-year, per-region_type non-null metric counts for smart default years."""
    query = text("""
        SELECT
            region_type,
            stat_year,
            count(*) AS total_regions,
            count(avg_sale_price_eur) AS with_sale_price,
            count(avg_woz_eur) AS with_woz,
            count(avg_income_recipient_eur) AS with_income,
            count(price_to_income_ratio) AS with_price_ratio,
            count(woz_to_income_ratio) AS with_woz_ratio,
            count(
                CASE
                    WHEN avg_sale_price_eur IS NOT NULL AND avg_woz_eur > 0 THEN 1
                END
            ) AS with_sale_woz_ratio
        FROM marts.mart_affordability
        WHERE stat_year >= 2019
        GROUP BY region_type, stat_year
        ORDER BY region_type, stat_year
    """)
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(query, conn)


def pick_default_year(
    coverage_df: pd.DataFrame,
    region_type: str,
    count_col: str,
    min_share: float = 0.50,
) -> int:
    """Pick the most recent year where at least min_share of regions have data."""
    sub = coverage_df[coverage_df["region_type"] == region_type].sort_values("stat_year")
    if sub.empty:
        return 2023
    qualified = sub[sub[count_col] >= (sub["total_regions"] * min_share)]
    if not qualified.empty:
        return int(qualified["stat_year"].max())
    non_zero = sub[sub[count_col] > 0]
    if not non_zero.empty:
        return int(non_zero["stat_year"].max())
    return int(sub["stat_year"].max())


@st.cache_data(ttl=3600, show_spinner=False)
def get_municipal_snapshot(stat_year: int) -> pd.DataFrame:
    """Return all Gemeente affordability rows for a single year."""
    query = text("""
        SELECT
            region_code,
            region_name,
            municipality_code,
            stat_year,
            population,
            avg_sale_price_eur,
            avg_woz_eur,
            avg_income_recipient_eur,
            avg_income_resident_eur,
            price_to_income_ratio,
            woz_to_income_ratio,
            ROUND(
                (avg_sale_price_eur / NULLIF(avg_woz_eur, 0))::numeric, 3
            )::double precision AS sale_to_woz_ratio,
            yoy_price_pct,
            yoy_ratio_change,
            has_merged_predecessor_data
        FROM marts.mart_affordability
        WHERE region_type = 'Gemeente'
          AND stat_year = :stat_year
        ORDER BY region_name
    """)
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(query, conn, params={"stat_year": stat_year})


@st.cache_data(ttl=3600, show_spinner=False)
def get_municipal_trends(
    municipality_codes: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Return 1995+ Gemeente time series (all municipalities or a filtered tuple)."""
    base_sql = """
        SELECT
            region_code,
            region_name,
            municipality_code,
            stat_year,
            population,
            avg_sale_price_eur,
            avg_woz_eur,
            avg_income_recipient_eur,
            price_to_income_ratio,
            woz_to_income_ratio,
            ROUND(
                (avg_sale_price_eur / NULLIF(avg_woz_eur, 0))::numeric, 3
            )::double precision AS sale_to_woz_ratio,
            yoy_price_pct,
            yoy_ratio_change,
            has_merged_predecessor_data
        FROM marts.mart_affordability
        WHERE region_type = 'Gemeente'
    """
    params: dict[str, object] = {}
    if municipality_codes:
        base_sql += " AND municipality_code = ANY(:codes)"
        params["codes"] = list(municipality_codes)
    base_sql += " ORDER BY region_name, stat_year"
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(text(base_sql), conn, params=params)


@st.cache_data(ttl=3600, show_spinner=False)
def get_national_median_trends() -> pd.DataFrame:
    """Return annual national median benchmark series across all active Gemeenten."""
    query = text("""
        SELECT
            stat_year,
            count(*) AS muni_count,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY avg_sale_price_eur
            ) AS avg_sale_price_eur,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY avg_woz_eur
            ) AS avg_woz_eur,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY avg_income_recipient_eur
            ) AS avg_income_recipient_eur,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY price_to_income_ratio
            ) AS price_to_income_ratio,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY woz_to_income_ratio
            ) AS woz_to_income_ratio,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY (avg_sale_price_eur / NULLIF(avg_woz_eur, 0))
            ) AS sale_to_woz_ratio,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY yoy_price_pct
            ) AS yoy_price_pct
        FROM marts.mart_affordability
        WHERE region_type = 'Gemeente'
        GROUP BY stat_year
        ORDER BY stat_year
    """)
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(query, conn)


@st.cache_data(ttl=3600, show_spinner=False)
def get_map_layer(
    stat_year: int,
    region_type: str,
    municipality_code: str | None = None,
) -> pd.DataFrame:
    """Return spatial mart rows with PostGIS GeoJSON strings for Plotly choropleths."""
    sql = """
        SELECT
            region_code,
            region_name,
            region_type,
            municipality_code,
            municipality_name,
            wijk_code,
            stat_year,
            population,
            avg_sale_price_eur,
            avg_woz_eur,
            avg_income_recipient_eur,
            price_to_income_ratio,
            woz_to_income_ratio,
            ROUND(
                (avg_sale_price_eur / NULLIF(avg_woz_eur, 0))::numeric, 3
            )::double precision AS sale_to_woz_ratio,
            yoy_price_pct,
            yoy_ratio_change,
            is_data_suppressed,
            centroid_lon,
            centroid_lat,
            CASE
                WHEN :simplify THEN ST_AsGeoJSON(
                    ST_SimplifyPreserveTopology(geometry, 0.0004), 4
                )
                ELSE ST_AsGeoJSON(geometry, 5)
            END AS geojson_str
        FROM marts.mart_buurt_map
        WHERE stat_year = :stat_year
          AND region_type = :region_type
    """
    params: dict[str, object] = {
        "stat_year": stat_year,
        "region_type": region_type,
        "simplify": municipality_code is None,
    }
    if municipality_code:
        sql += " AND municipality_code = :municipality_code"
        params["municipality_code"] = municipality_code
    sql += " ORDER BY region_name"
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(text(sql), conn, params=params)


@st.cache_data(ttl=3600, show_spinner=False)
def get_municipal_forecasts(
    municipality_codes: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Return statsmodels ETS forecast rows (point + 80% CI) from marts.mart_forecast."""
    base_sql = """
        SELECT
            region_code,
            region_name,
            municipality_code,
            metric_name,
            stat_year,
            point_forecast,
            ci_lower_80,
            ci_upper_80,
            model_spec,
            train_obs,
            last_observed_year,
            aic
        FROM marts.mart_forecast
        WHERE 1 = 1
    """
    params: dict[str, object] = {}
    if municipality_codes:
        base_sql += " AND municipality_code = ANY(:codes)"
        params["codes"] = list(municipality_codes)
    base_sql += " ORDER BY region_name, metric_name, stat_year"
    try:
        with get_db_engine().connect() as conn:
            return pd.read_sql_query(text(base_sql), conn, params=params)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def get_price_convergence(
    base_year: int = 2019,
    end_year: int = 2025,
    ratio_year: int = 2024,
) -> pd.DataFrame:
    """Return cross-sectional baseline price vs cumulative % growth across all Gemeenten."""
    query = text("""
        WITH base_yr AS (
            SELECT
                municipality_code,
                avg_sale_price_eur AS base_price_eur
            FROM marts.mart_affordability
            WHERE region_type = 'Gemeente'
              AND stat_year = :base_year
              AND avg_sale_price_eur IS NOT NULL
        ),
        end_yr AS (
            SELECT
                municipality_code,
                region_name,
                population,
                avg_sale_price_eur AS end_price_eur
            FROM marts.mart_affordability
            WHERE region_type = 'Gemeente'
              AND stat_year = :end_year
              AND avg_sale_price_eur IS NOT NULL
        ),
        rat_yr AS (
            SELECT
                municipality_code,
                price_to_income_ratio
            FROM marts.mart_affordability
            WHERE region_type = 'Gemeente'
              AND stat_year = :ratio_year
        )
        SELECT
            e.municipality_code,
            e.region_name,
            e.population,
            b.base_price_eur,
            e.end_price_eur,
            ROUND(
                (
                    ((e.end_price_eur - b.base_price_eur) / NULLIF(b.base_price_eur, 0))
                    * 100.0
                )::numeric,
                2
            )::double precision AS cum_growth_pct,
            r.price_to_income_ratio
        FROM end_yr e
        INNER JOIN base_yr b USING (municipality_code)
        LEFT JOIN rat_yr r USING (municipality_code)
        ORDER BY cum_growth_pct DESC
    """)
    with get_db_engine().connect() as conn:
        return pd.read_sql_query(
            query,
            conn,
            params={
                "base_year": base_year,
                "end_year": end_year,
                "ratio_year": ratio_year,
            },
        )


@st.cache_data(ttl=3600, show_spinner=False)
def get_backtest_results(
    municipality_codes: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Return precomputed 2022 holdout backtest rows from marts.mart_forecast_backtest."""
    base_sql = """
        SELECT
            region_code,
            region_name,
            municipality_code,
            metric_name,
            cutoff_year,
            stat_year,
            horizon_years,
            model_spec,
            actual_value,
            ets_forecast,
            ci_lower_80,
            ci_upper_80,
            naive_forecast,
            ets_ape_pct,
            naive_ape_pct,
            in_ci_80
        FROM marts.mart_forecast_backtest
        WHERE 1 = 1
    """
    params: dict[str, object] = {}
    if municipality_codes:
        base_sql += " AND municipality_code = ANY(:codes)"
        params["codes"] = list(municipality_codes)
    base_sql += " ORDER BY stat_year, region_name"
    try:
        with get_db_engine().connect() as conn:
            return pd.read_sql_query(text(base_sql), conn, params=params)
    except Exception:
        return pd.DataFrame()
