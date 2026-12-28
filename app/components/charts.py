"""Reusable Plotly figure builders for maps, rankings, and time-series trends."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from app.components.filters import LIGHT_PALETTE, ThemePalette

CHOROPLETH_CLS = go.Choroplethmap if hasattr(go, "Choroplethmap") else go.Choroplethmapbox
LAYOUT_MAP_KEY = "map" if hasattr(go, "Choroplethmap") else "mapbox"

_SERIES_COLORS: tuple[str, ...] = (
    "#3b82f6",
    "#e05a47",
    "#2a9d8f",
    "#f59e0b",
    "#8b5cf6",
    "#ec4899",
    "#10b981",
    "#06b6d4",
    "#f97316",
    "#6366f1",
)


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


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


def _benchmark_color(palette: ThemePalette) -> str:
    return "#cbd5e1" if palette.dark_mode else "#334155"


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
        return 52.20, 5.30, 6.6
    center_lat = float((lats.min() + lats.max()) / 2.0)
    center_lon = float((lons.min() + lons.max()) / 2.0)
    span = max(float(lats.max() - lats.min()), float(lons.max() - lons.min()) * 0.62)
    if span > 2.0:
        zoom = 6.5
    elif span > 1.1:
        zoom = 7.8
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
    has_sale_woz = "sale_to_woz_ratio" in frame.columns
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
        elif metric_col == "sale_to_woz_ratio" and has_sale_woz:
            lines.append(f"Sale Price / WOZ: <b>{_fmt_ratio(r.sale_to_woz_ratio)}</b>")
        if r.region_type == "Gemeente":
            lines.append(f"Avg Sale Price: {_fmt_eur(r.avg_sale_price_eur)}")
            if has_sale_woz and metric_col != "sale_to_woz_ratio":
                lines.append(f"Sale Price / WOZ: {_fmt_ratio(r.sale_to_woz_ratio)}")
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
    line_width = 0.75 if is_gm else 0.35
    if len(df) > 2500:
        line_width = 0.20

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
    forecast_df: pd.DataFrame | None = None,
    benchmark_df: pd.DataFrame | None = None,
    parity_line: float | None = None,
) -> go.Figure:
    """Build a multi-municipality trend chart with optional NL median & 80% CI ETS fan."""
    fig = go.Figure()
    sub = df[df[metric_col].notna()].copy()

    if is_currency:
        val_fmt = "EUR %{y:,.0f}"
        fc_fmt = (
            "Forecast (%{customdata[2]}): <b>EUR %{y:,.0f}</b>"
            " (80% CI: EUR %{customdata[0]:,.0f} – EUR %{customdata[1]:,.0f})"
        )
    elif is_percent:
        val_fmt = "%{y:+.1f}%"
        fc_fmt = "Forecast: %{y:+.1f}%"
    else:
        val_fmt = "%{y:.2f}x"
        fc_fmt = (
            "Forecast (%{customdata[2]}): <b>%{y:.2f}x</b>"
            " (80% CI: %{customdata[0]:.2f}x – %{customdata[1]:.2f}x)"
        )

    if benchmark_df is not None and not benchmark_df.empty and metric_col in benchmark_df.columns:
        bm = benchmark_df.dropna(subset=[metric_col]).sort_values("stat_year")
        if not sub.empty:
            min_yr = int(sub["stat_year"].min())
            max_yr = int(sub["stat_year"].max())
            bm = bm[(bm["stat_year"] >= min_yr) & (bm["stat_year"] <= max_yr)]
        if not bm.empty:
            bm_color = _benchmark_color(palette)
            fig.add_trace(
                go.Scatter(
                    x=bm["stat_year"],
                    y=bm[metric_col],
                    mode="lines",
                    name="NL Median (342 gemeenten)",
                    line=dict(color=bm_color, width=2.4, dash="dot"),
                    hovertemplate=(f"<b>NL Median</b> (%{{x}})<br>{val_fmt}<extra></extra>"),
                )
            )

    fc_metric = pd.DataFrame()
    if forecast_df is not None and not forecast_df.empty and "metric_name" in forecast_df.columns:
        fc_metric = forecast_df[forecast_df["metric_name"] == metric_col].copy()

    for idx, (muni_code, group) in enumerate(sub.groupby("municipality_code", sort=False)):
        group = group.sort_values("stat_year")
        color = _SERIES_COLORS[idx % len(_SERIES_COLORS)]
        latest_name = str(group["region_name"].iloc[-1])
        stitched = bool(group["has_merged_predecessor_data"].fillna(False).any())
        label = f"{latest_name} *" if stitched else latest_name

        fig.add_trace(
            go.Scatter(
                x=group["stat_year"],
                y=group[metric_col],
                mode="lines+markers",
                name=label,
                legendgroup=str(muni_code),
                marker=dict(size=5, color=color),
                line=dict(width=2.4, color=color),
                hovertemplate=(f"<b>{latest_name}</b> (%{{x}})<br>{val_fmt}<extra></extra>"),
            )
        )

        if not fc_metric.empty:
            muni_fc = fc_metric[fc_metric["municipality_code"] == muni_code].sort_values(
                "stat_year"
            )
            last_yr = int(group["stat_year"].iloc[-1])
            last_val = float(group[metric_col].iloc[-1])
            muni_fc = muni_fc[muni_fc["stat_year"] > last_yr]
            if not muni_fc.empty:
                fc_years = muni_fc["stat_year"].astype(int).tolist()
                fc_mean = muni_fc["point_forecast"].astype(float).tolist()
                fc_lo = muni_fc["ci_lower_80"].astype(float).tolist()
                fc_hi = muni_fc["ci_upper_80"].astype(float).tolist()

                fig.add_trace(
                    go.Scatter(
                        x=[last_yr, *fc_years, *reversed(fc_years), last_yr],
                        y=[last_val, *fc_hi, *reversed(fc_lo), last_val],
                        fill="toself",
                        fillcolor=_hex_to_rgba(color, 0.16),
                        line=dict(color="rgba(0,0,0,0)", width=0),
                        hoverinfo="skip",
                        showlegend=False,
                        legendgroup=str(muni_code),
                        name=f"{latest_name} 80% CI",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=[last_yr, *fc_years],
                        y=[last_val, *fc_mean],
                        mode="lines",
                        line=dict(color=color, width=2.2, dash="dash"),
                        hoverinfo="skip",
                        showlegend=False,
                        legendgroup=str(muni_code),
                        name=f"{latest_name} forecast line",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=fc_years,
                        y=fc_mean,
                        mode="markers",
                        marker=dict(size=6, symbol="diamond", color=color),
                        customdata=muni_fc[["ci_lower_80", "ci_upper_80", "model_spec"]],
                        hovertemplate=(f"<b>{latest_name}</b> (%{{x}})<br>{fc_fmt}<extra></extra>"),
                        showlegend=False,
                        legendgroup=str(muni_code),
                        name=f"{latest_name} forecast",
                    )
                )

    if parity_line is not None:
        fig.add_hline(
            y=parity_line,
            line_dash="dash",
            line_width=1.4,
            line_color=_benchmark_color(palette),
            annotation_text=f"Parity ({parity_line:.2f}x)",
            annotation_position="bottom right",
            annotation_font_color=palette.font_color,
        )

    all_years = sub["stat_year"].dropna()
    year_span = int(all_years.max() - all_years.min()) if len(all_years) >= 2 else 10
    x_dtick = 1 if year_span <= 10 else 5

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
            dtick=x_dtick,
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


def build_indexed_divergence_chart(
    df: pd.DataFrame,
    base_year: int = 2019,
    palette: ThemePalette = LIGHT_PALETTE,
    benchmark_df: pd.DataFrame | None = None,
) -> go.Figure:
    """Build a base_year=100 scissors chart comparing sale-price vs personal-income growth."""
    fig = go.Figure()
    sub = df[df["stat_year"] >= base_year].copy()

    if benchmark_df is not None and not benchmark_df.empty:
        bm = benchmark_df[benchmark_df["stat_year"] >= base_year].sort_values("stat_year")
        bm_base = bm[bm["stat_year"] == base_year]
        if not bm_base.empty:
            bm_color = _benchmark_color(palette)
            p0 = float(bm_base["avg_sale_price_eur"].iloc[0])
            i0 = float(bm_base["avg_income_recipient_eur"].iloc[0])
            if pd.notna(p0) and p0 > 0:
                bm_p = bm.dropna(subset=["avg_sale_price_eur"])
                fig.add_trace(
                    go.Scatter(
                        x=bm_p["stat_year"],
                        y=(bm_p["avg_sale_price_eur"] / p0) * 100.0,
                        mode="lines",
                        name="NL Median — Sale Price",
                        legendgroup="NL_MEDIAN",
                        line=dict(color=bm_color, width=2.1, dash="dash"),
                        hovertemplate=(
                            "<b>NL Median — Sale Price</b> (%{x})<br>"
                            "Index: <b>%{y:.1f}</b><extra></extra>"
                        ),
                    )
                )
            if pd.notna(i0) and i0 > 0:
                bm_i = bm.dropna(subset=["avg_income_recipient_eur"])
                fig.add_trace(
                    go.Scatter(
                        x=bm_i["stat_year"],
                        y=(bm_i["avg_income_recipient_eur"] / i0) * 100.0,
                        mode="lines",
                        name="NL Median — Personal Income",
                        legendgroup="NL_MEDIAN",
                        line=dict(color=bm_color, width=1.9, dash="dot"),
                        hovertemplate=(
                            "<b>NL Median — Personal Income</b> (%{x})<br>"
                            "Index: <b>%{y:.1f}</b><extra></extra>"
                        ),
                    )
                )

    for idx, (muni_code, group) in enumerate(sub.groupby("municipality_code", sort=False)):
        group = group.sort_values("stat_year")
        color = _SERIES_COLORS[idx % len(_SERIES_COLORS)]
        latest_name = str(group["region_name"].iloc[-1])

        base_price_rows = group[
            (group["stat_year"] == base_year) & group["avg_sale_price_eur"].notna()
        ]
        base_inc_rows = group[
            (group["stat_year"] == base_year) & group["avg_income_recipient_eur"].notna()
        ]

        if not base_price_rows.empty:
            p_base = float(base_price_rows["avg_sale_price_eur"].iloc[0])
            p_sub = group.dropna(subset=["avg_sale_price_eur"])
            if p_base > 0 and not p_sub.empty:
                fig.add_trace(
                    go.Scatter(
                        x=p_sub["stat_year"],
                        y=(p_sub["avg_sale_price_eur"] / p_base) * 100.0,
                        mode="lines+markers",
                        name=f"{latest_name} — Sale Price",
                        legendgroup=str(muni_code),
                        marker=dict(size=6, symbol="circle", color=color),
                        line=dict(width=2.5, color=color),
                        customdata=p_sub[["avg_sale_price_eur"]],
                        hovertemplate=(
                            f"<b>{latest_name} — Sale Price</b> (%{{x}})<br>"
                            "Index: <b>%{y:.1f}</b> (EUR %{customdata[0]:,.0f})<extra></extra>"
                        ),
                    )
                )

        if not base_inc_rows.empty:
            i_base = float(base_inc_rows["avg_income_recipient_eur"].iloc[0])
            i_sub = group.dropna(subset=["avg_income_recipient_eur"])
            if i_base > 0 and not i_sub.empty:
                fig.add_trace(
                    go.Scatter(
                        x=i_sub["stat_year"],
                        y=(i_sub["avg_income_recipient_eur"] / i_base) * 100.0,
                        mode="lines+markers",
                        name=f"{latest_name} — Personal Income",
                        legendgroup=str(muni_code),
                        marker=dict(size=6, symbol="square-open", color=color),
                        line=dict(width=2.1, color=color, dash="dot"),
                        customdata=i_sub[["avg_income_recipient_eur"]],
                        hovertemplate=(
                            f"<b>{latest_name} — Personal Income</b> (%{{x}})<br>"
                            "Index: <b>%{y:.1f}</b> (EUR %{customdata[0]:,.0f})<extra></extra>"
                        ),
                    )
                )

    fig.add_hline(
        y=100.0,
        line_dash="solid",
        line_width=1.1,
        line_color=palette.grid_color,
    )

    fig.update_layout(
        template=palette.plotly_template,
        paper_bgcolor=palette.paper_bg,
        plot_bgcolor=palette.plot_bg,
        font=dict(color=palette.font_color),
        hoverlabel=_hoverlabel_cfg(palette),
        height=470,
        hovermode="x unified",
        margin=dict(l=15, r=15, t=25, b=20),
        xaxis=dict(
            title=dict(text="Year", font=dict(color=palette.font_color)),
            tickfont=dict(color=palette.font_color),
            dtick=1,
            gridcolor=palette.grid_color,
        ),
        yaxis=dict(
            title=dict(
                text=f"Cumulative Growth Index ({base_year} = 100)",
                font=dict(color=palette.font_color),
            ),
            tickfont=dict(color=palette.font_color),
            gridcolor=palette.grid_color,
        ),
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


def build_convergence_scatter_chart(
    df: pd.DataFrame,
    base_year: int = 2019,
    end_year: int = 2025,
    focal_code: str | None = None,
    palette: ThemePalette = LIGHT_PALETTE,
) -> tuple[go.Figure, dict[str, float]]:
    """Build a 342-municipality baseline-price vs % growth scatter with OLS trendline."""
    clean = df.dropna(subset=["base_price_eur", "cum_growth_pct"]).copy()
    fig = go.Figure()
    stats: dict[str, float] = {
        "n": float(len(clean)),
        "slope_per_100k": 0.0,
        "pearson_r": 0.0,
        "r_squared": 0.0,
        "median_growth_pct": 0.0,
    }
    if clean.empty:
        return fig, stats

    x_arr = clean["base_price_eur"].astype(float).to_numpy()
    y_arr = clean["cum_growth_pct"].astype(float).to_numpy()
    stats["median_growth_pct"] = float(np.median(y_arr))

    if len(clean) >= 3:
        slope, intercept = np.polyfit(x_arr, y_arr, 1)
        r_val = float(np.corrcoef(x_arr, y_arr)[0, 1])
        stats["slope_per_100k"] = float(slope * 100_000.0)
        stats["pearson_r"] = r_val
        stats["r_squared"] = float(r_val**2)
    else:
        slope, intercept = 0.0, float(y_arr.mean())

    ratios = clean["price_to_income_ratio"].astype(float)
    med_ratio = float(ratios.dropna().median()) if ratios.notna().any() else 10.5
    color_vals = ratios.fillna(med_ratio)
    cmin = float(ratios.quantile(0.04)) if ratios.notna().sum() >= 12 else float(color_vals.min())
    cmax = float(ratios.quantile(0.96)) if ratios.notna().sum() >= 12 else float(color_vals.max())

    ratio_labels = [
        f"{float(v):.2f}x" if pd.notna(v) else "Suppressed (<2k pop.)"
        for v in clean["price_to_income_ratio"]
    ]
    custom = np.column_stack(
        [
            clean["region_name"].astype(str),
            clean["municipality_code"].astype(str),
            clean["end_price_eur"].astype(float),
            ratio_labels,
        ]
    )

    fig.add_trace(
        go.Scatter(
            x=clean["base_price_eur"],
            y=clean["cum_growth_pct"],
            mode="markers",
            name=f"Municipalities (n={len(clean)})",
            marker=dict(
                size=8.5,
                opacity=0.84,
                color=color_vals,
                colorscale="YlOrRd",
                cmin=cmin,
                cmax=cmax,
                line=dict(width=0.7, color=palette.border_color),
                colorbar=dict(
                    title=dict(
                        text="2024 Price / Income",
                        font=dict(color=palette.font_color),
                    ),
                    tickfont=dict(color=palette.font_color),
                    ticksuffix="x",
                ),
            ),
            customdata=custom,
            hovertemplate=(
                "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                f"{base_year} Sale Price: <b>EUR %{{x:,.0f}}</b><br>"
                f"{end_year} Sale Price: <b>EUR %{{customdata[2]:,.0f}}</b><br>"
                f"{base_year}–{end_year} Growth: <b>%{{y:+.1f}}%</b><br>"
                "2024 Price / Income: %{customdata[3]}<extra></extra>"
            ),
        )
    )

    if len(clean) >= 3:
        x_line = np.linspace(float(x_arr.min()), float(x_arr.max()), 100)
        y_line = slope * x_line + intercept
        fig.add_trace(
            go.Scatter(
                x=x_line,
                y=y_line,
                mode="lines",
                name=f"OLS Trend ({stats['slope_per_100k']:+.1f} pp / EUR 100k)",
                line=dict(color=_benchmark_color(palette), width=2.3, dash="dash"),
                hoverinfo="skip",
            )
        )

    if focal_code:
        focal_sub = clean[clean["municipality_code"] == focal_code]
        if not focal_sub.empty:
            f_row = focal_sub.iloc[0]
            accent = "#38bdf8" if palette.dark_mode else "#1d4ed8"
            fig.add_trace(
                go.Scatter(
                    x=[float(f_row["base_price_eur"])],
                    y=[float(f_row["cum_growth_pct"])],
                    mode="markers+text",
                    name=f"Spotlight: {f_row['region_name']}",
                    text=[str(f_row["region_name"])],
                    textposition="top center",
                    textfont=dict(color=palette.font_color, size=12),
                    marker=dict(
                        size=15,
                        symbol="circle-open",
                        color=accent,
                        line=dict(width=3.0, color=accent),
                    ),
                    hoverinfo="skip",
                )
            )

    fig.update_layout(
        template=palette.plotly_template,
        paper_bgcolor=palette.paper_bg,
        plot_bgcolor=palette.plot_bg,
        font=dict(color=palette.font_color),
        hoverlabel=_hoverlabel_cfg(palette),
        height=470,
        margin=dict(l=15, r=20, t=30, b=20),
        xaxis=dict(
            title=dict(
                text=f"{base_year} Baseline Average Sale Price (EUR)",
                font=dict(color=palette.font_color),
            ),
            tickprefix="EUR ",
            tickfont=dict(color=palette.font_color),
            gridcolor=palette.grid_color,
        ),
        yaxis=dict(
            title=dict(
                text=f"Cumulative Sale Price Growth {base_year}–{end_year} (%)",
                font=dict(color=palette.font_color),
            ),
            ticksuffix="%",
            tickfont=dict(color=palette.font_color),
            gridcolor=palette.grid_color,
        ),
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
    return fig, stats
