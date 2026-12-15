"""Reusable Plotly figure builders for maps, rankings, and time-series trends."""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go

from app.components.filters import LIGHT_PALETTE, ThemePalette

CHOROPLETH_CLS = go.Choroplethmap if hasattr(go, "Choroplethmap") else go.Choroplethmapbox
LAYOUT_MAP_KEY = "map" if hasattr(go, "Choroplethmap") else "mapbox"


def _fmt_eur(val: object) -> str:
    return f"EUR {float(val):,.0f}" if pd.notna(val) else "Suppressed / Not published"


def _fmt_ratio(val: object) -> str:
    return f"{float(val):.2f}x" if pd.notna(val) else "Suppressed / Not published"


def _hoverlabel_cfg(palette: ThemePalette) -> dict[str, object]:
    return {
        "bgcolor": palette.hover_bg,
        "bordercolor": palette.hover_border,
        "font": {"color": palette.font_color, "size": 13},
    }


def _build_feature_collection(frame: pd.DataFrame) -> dict[str, object]:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": row.region_code,
                "geometry": json.loads(row.geojson_str),
            }
            for row in frame.itertuples(index=False)
        ],
    }


def _compute_view_state(frame: pd.DataFrame) -> tuple[float, float, float]:
    """Compute map center (lat, lon) and zoom level from centroid spread."""
    lats = frame["centroid_lat"].dropna()
    lons = frame["centroid_lon"].dropna()
    if lats.empty or lons.empty:
        return 52.20, 4.75, 8.0

    center_lat = float((lats.min() + lats.max()) / 2.0)
    center_lon = float((lons.min() + lons.max()) / 2.0)
    span = max(float(lats.max() - lats.min()), float(lons.max() - lons.min()) * 0.62)

    if span > 1.1:
        zoom = 7.9
    elif span > 0.55:
        zoom = 8.7
    elif span > 0.25:
        zoom = 10.1
    elif span > 0.12:
        zoom = 11.0
    else:
        zoom = 11.8
    return center_lat, center_lon, zoom


def _build_hover_texts(frame: pd.DataFrame, metric_col: str) -> list[str]:
    texts: list[str] = []
    for r in frame.itertuples(index=False):
        muni_suffix = (
            f" ({r.municipality_name})"
            if r.region_type != "Gemeente" and pd.notna(r.municipality_name)
            else ""
        )
        lines = [f"<b>{r.region_name}</b>{muni_suffix} [{r.region_code}]"]
        if metric_col == "price_to_income_ratio":
            lines.append(f"Sale Price / Income: <b>{_fmt_ratio(r.price_to_income_ratio)}</b>")
        elif metric_col == "woz_to_income_ratio":
            lines.append(f"WOZ / Income: <b>{_fmt_ratio(r.woz_to_income_ratio)}</b>")

        if r.region_type == "Gemeente":
            lines.append(f"Avg Sale Price: {_fmt_eur(r.avg_sale_price_eur)}")
        lines.append(f"Avg WOZ Valuation: {_fmt_eur(r.avg_woz_eur)}")
        lines.append(f"Avg Personal Income: {_fmt_eur(r.avg_income_recipient_eur)}")
        if pd.notna(r.population):
            lines.append(f"Population: {int(r.population):,}")
        texts.append("<br>".join(lines))
    return texts


def build_choropleth_map(
    df: pd.DataFrame,
    metric_col: str,
    colorbar_title: str,
    palette: ThemePalette = LIGHT_PALETTE,
    is_currency: bool = False,
    height: int = 640,
) -> go.Figure:
    """Build a translucent PostGIS-backed choropleth map over Carto tiles."""
    valid = df[df[metric_col].notna()].copy()
    missing = df[df[metric_col].isna()].copy()

    is_gm = not df.empty and df["region_type"].iloc[0] == "Gemeente"
    line_width = 0.85 if is_gm else 0.35
    if len(df) > 2500:
        line_width = 0.22

    fig = go.Figure()

    if not missing.empty:
        fig.add_trace(
            CHOROPLETH_CLS(
                geojson=_build_feature_collection(missing),
                locations=missing["region_code"],
                z=[0] * len(missing),
                colorscale=[[0, palette.suppressed_fill], [1, palette.suppressed_fill]],
                showscale=False,
                marker_opacity=0.32,
                marker_line_width=line_width,
                marker_line_color=palette.suppressed_line,
                hoverinfo="text",
                text=_build_hover_texts(missing, metric_col),
                name="Suppressed / No data",
            )
        )

    if not valid.empty:
        series = valid[metric_col].astype(float)
        if len(series) >= 12:
            zmin = float(series.quantile(0.04))
            zmax = float(series.quantile(0.96))
        else:
            zmin = float(series.min())
            zmax = float(series.max())
        if zmax <= zmin:
            zmax = zmin + 1.0

        colorbar_cfg: dict[str, object] = {
            "title": dict(text=colorbar_title, font=dict(color=palette.font_color)),
            "tickfont": dict(color=palette.font_color),
        }
        if is_currency:
            colorbar_cfg["tickprefix"] = "EUR "
        else:
            colorbar_cfg["ticksuffix"] = "x"

        fig.add_trace(
            CHOROPLETH_CLS(
                geojson=_build_feature_collection(valid),
                locations=valid["region_code"],
                z=series,
                colorscale="YlOrRd",
                zmin=zmin,
                zmax=zmax,
                marker_opacity=0.65,
                marker_line_width=line_width,
                marker_line_color=palette.border_color,
                colorbar=colorbar_cfg,
                hoverinfo="text",
                text=_build_hover_texts(valid, metric_col),
                name=colorbar_title,
            )
        )

    center_lat, center_lon, zoom = _compute_view_state(df)
    fig.update_layout(
        template=palette.plotly_template,
        paper_bgcolor=palette.paper_bg,
        plot_bgcolor=palette.plot_bg,
        font=dict(color=palette.font_color),
        hoverlabel=_hoverlabel_cfg(palette),
        height=height,
        margin=dict(l=0, r=0, t=8, b=0),
        **{
            LAYOUT_MAP_KEY: dict(
                style=palette.map_style,
                center=dict(lat=center_lat, lon=center_lon),
                zoom=zoom,
            )
        },
    )
    return fig


def build_extremes_bar_chart(
    df: pd.DataFrame,
    metric_col: str,
    title: str,
    bar_color: str,
    palette: ThemePalette = LIGHT_PALETTE,
) -> go.Figure:
    """Build a horizontal ranked bar chart for top/bottom municipalities."""
    ordered = df.sort_values(metric_col, ascending=True)
    fig = go.Figure(
        go.Bar(
            x=ordered[metric_col],
            y=ordered["region_name"],
            orientation="h",
            marker_color=bar_color,
            text=[f"{v:.2f}x" for v in ordered[metric_col]],
            textfont=dict(color=palette.font_color),
            textposition="outside",
            customdata=ordered[["avg_sale_price_eur", "avg_income_recipient_eur"]],
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Price-to-Income: <b>%{x:.2f}x</b><br>"
                "Avg Sale Price: EUR %{customdata[0]:,.0f}<br>"
                "Avg Personal Income: EUR %{customdata[1]:,.0f}<extra></extra>"
            ),
        )
    )
    max_x = float(ordered[metric_col].max()) if not ordered.empty else 15.0
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=palette.font_color)),
        template=palette.plotly_template,
        paper_bgcolor=palette.paper_bg,
        plot_bgcolor=palette.plot_bg,
        font=dict(color=palette.font_color),
        hoverlabel=_hoverlabel_cfg(palette),
        height=340,
        margin=dict(l=10, r=45, t=42, b=25),
        xaxis=dict(
            title=dict(
                text="Sale Price / Personal Income (x)",
                font=dict(color=palette.font_color),
            ),
            tickfont=dict(color=palette.font_color),
            range=[0, max_x * 1.18],
            gridcolor=palette.grid_color,
        ),
        yaxis=dict(title="", tickfont=dict(color=palette.font_color)),
    )
    return fig


def build_trend_line_chart(
    df: pd.DataFrame,
    metric_col: str,
    y_title: str,
    palette: ThemePalette = LIGHT_PALETTE,
    is_currency: bool = False,
    is_percent: bool = False,
) -> go.Figure:
    """Build a 1995-2025 multi-municipality line chart."""
    fig = go.Figure()
    sub = df[df[metric_col].notna()].copy()

    for _, group in sub.groupby("municipality_code", sort=False):
        group = group.sort_values("stat_year")
        latest_name = str(group["region_name"].iloc[-1])
        stitched = bool(group["has_merged_predecessor_data"].fillna(False).any())
        label = f"{latest_name} *" if stitched else latest_name

        if is_currency:
            val_fmt = "EUR %{y:,.0f}"
        elif is_percent:
            val_fmt = "%{y:+.1f}%"
        else:
            val_fmt = "%{y:.2f}x"

        fig.add_trace(
            go.Scatter(
                x=group["stat_year"],
                y=group[metric_col],
                mode="lines+markers",
                name=label,
                marker=dict(size=5),
                line=dict(width=2.4),
                hovertemplate=(f"<b>{latest_name}</b> (%{{x}})<br>{val_fmt}<extra></extra>"),
            )
        )

    yaxis_cfg: dict[str, object] = dict(
        title=dict(text=y_title, font=dict(color=palette.font_color)),
        tickfont=dict(color=palette.font_color),
        gridcolor=palette.grid_color,
    )
    if is_currency:
        yaxis_cfg["tickprefix"] = "EUR "
    elif is_percent:
        yaxis_cfg["ticksuffix"] = "%"
    else:
        yaxis_cfg["ticksuffix"] = "x"

    fig.update_layout(
        template=palette.plotly_template,
        paper_bgcolor=palette.paper_bg,
        plot_bgcolor=palette.plot_bg,
        font=dict(color=palette.font_color),
        hoverlabel=_hoverlabel_cfg(palette),
        height=460,
        hovermode="x unified",
        margin=dict(l=15, r=15, t=25, b=20),
        xaxis=dict(
            title=dict(text="Year", font=dict(color=palette.font_color)),
            tickfont=dict(color=palette.font_color),
            dtick=5,
            gridcolor=palette.grid_color,
        ),
        yaxis=yaxis_cfg,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(color=palette.font_color),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return fig
