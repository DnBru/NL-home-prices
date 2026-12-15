"""DB-free unit tests for Phase 5 dashboard logic and Plotly figure builders."""

from __future__ import annotations

import pandas as pd

from app.components.charts import (
    LAYOUT_MAP_KEY,
    build_choropleth_map,
    build_extremes_bar_chart,
    build_trend_line_chart,
)
from app.components.filters import DARK_PALETTE, LIGHT_PALETTE
from app.data_access import pick_default_year


def test_pick_default_year_respects_coverage_threshold() -> None:
    cov = pd.DataFrame(
        [
            {
                "region_type": "Buurt",
                "stat_year": 2023,
                "total_regions": 100,
                "with_r": 88,
                "with_w": 90,
            },
            {
                "region_type": "Buurt",
                "stat_year": 2024,
                "total_regions": 100,
                "with_r": 12,
                "with_w": 91,
            },
            {
                "region_type": "Buurt",
                "stat_year": 2025,
                "total_regions": 100,
                "with_r": 0,
                "with_w": 92,
            },
        ]
    )
    assert pick_default_year(cov, "Buurt", "with_r") == 2023
    assert pick_default_year(cov, "Buurt", "with_w") == 2025


def test_choropleth_switches_carto_basemap_and_splits_suppressed() -> None:
    square_geojson = (
        '{"type":"MultiPolygon","coordinates":'
        "[[[[4.45,51.90],[4.50,51.90],[4.50,51.95],[4.45,51.95],[4.45,51.90]]]]}"
    )
    df = pd.DataFrame(
        [
            {
                "region_code": "BU05990101",
                "region_name": "Stadsdriehoek",
                "region_type": "Buurt",
                "municipality_name": "Rotterdam",
                "population": 8500,
                "avg_sale_price_eur": None,
                "avg_woz_eur": 360000.0,
                "avg_income_recipient_eur": 40000.0,
                "price_to_income_ratio": None,
                "woz_to_income_ratio": 9.0,
                "centroid_lon": 4.48,
                "centroid_lat": 51.92,
                "geojson_str": square_geojson,
            },
            {
                "region_code": "BU05990999",
                "region_name": "Botlek",
                "region_type": "Buurt",
                "municipality_name": "Rotterdam",
                "population": 15,
                "avg_sale_price_eur": None,
                "avg_woz_eur": None,
                "avg_income_recipient_eur": None,
                "price_to_income_ratio": None,
                "woz_to_income_ratio": None,
                "centroid_lon": 4.30,
                "centroid_lat": 51.88,
                "geojson_str": square_geojson,
            },
        ]
    )
    fig_light = build_choropleth_map(
        df, "woz_to_income_ratio", "WOZ / Income", palette=LIGHT_PALETTE
    )
    fig_dark = build_choropleth_map(df, "woz_to_income_ratio", "WOZ / Income", palette=DARK_PALETTE)

    assert len(fig_light.data) == 2
    assert fig_light.layout[LAYOUT_MAP_KEY].style == "carto-positron"
    assert fig_dark.layout[LAYOUT_MAP_KEY].style == "carto-darkmatter"
    assert fig_dark.layout.hoverlabel.bgcolor == DARK_PALETTE.hover_bg


def test_extremes_and_trend_charts_flag_merger_stitched_series() -> None:
    snap = pd.DataFrame(
        [
            {
                "region_name": "Blaricum",
                "price_to_income_ratio": 15.60,
                "avg_sale_price_eur": 993994.0,
                "avg_income_recipient_eur": 63700.0,
            },
            {
                "region_name": "Den Helder",
                "price_to_income_ratio": 7.56,
                "avg_sale_price_eur": 291964.0,
                "avg_income_recipient_eur": 38600.0,
            },
        ]
    )
    bar_fig = build_extremes_bar_chart(
        snap, "price_to_income_ratio", "Extremes", "#e05a47", palette=DARK_PALETTE
    )
    assert len(bar_fig.data) == 1
    assert bar_fig.layout.hoverlabel.bgcolor == DARK_PALETTE.hover_bg

    trends = pd.DataFrame(
        [
            {
                "municipality_code": "GM1992",
                "region_name": "Voorne aan Zee",
                "stat_year": 2020,
                "avg_sale_price_eur": 340000.0,
                "has_merged_predecessor_data": True,
            },
            {
                "municipality_code": "GM0344",
                "region_name": "Utrecht",
                "stat_year": 2020,
                "avg_sale_price_eur": 415000.0,
                "has_merged_predecessor_data": False,
            },
        ]
    )
    trend_fig = build_trend_line_chart(
        trends, "avg_sale_price_eur", "Sale Price", palette=DARK_PALETTE, is_currency=True
    )
    trace_names = [t.name for t in trend_fig.data]
    assert "Voorne aan Zee *" in trace_names
    assert "Utrecht" in trace_names
    assert trend_fig.layout.hoverlabel.bgcolor == DARK_PALETTE.hover_bg
    assert trend_fig.layout.hoverlabel.font.color == DARK_PALETTE.font_color


def test_normalize_sqlalchemy_url_enforces_psycopg_v3() -> None:
    from app.data_access import _normalize_sqlalchemy_url

    assert (
        _normalize_sqlalchemy_url("postgres://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        _normalize_sqlalchemy_url("postgresql://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        _normalize_sqlalchemy_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
