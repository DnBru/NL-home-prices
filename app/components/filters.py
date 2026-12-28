"""Sidebar theme switch, reusable filter widgets, and attribution footer."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st


@dataclass(frozen=True)
class ThemePalette:
    """Coordinated colours and styles for Light and Dark dashboard modes."""

    dark_mode: bool
    map_style: str
    plotly_template: str
    paper_bg: str
    plot_bg: str
    font_color: str
    grid_color: str
    border_color: str
    suppressed_fill: str
    suppressed_line: str
    hover_bg: str
    hover_border: str


LIGHT_PALETTE = ThemePalette(
    dark_mode=False,
    map_style="carto-positron",
    plotly_template="plotly_white",
    paper_bg="rgba(0,0,0,0)",
    plot_bg="rgba(0,0,0,0)",
    font_color="#1f2933",
    grid_color="#e5e7eb",
    border_color="#4a5568",
    suppressed_fill="#d9dde2",
    suppressed_line="#9aa1ab",
    hover_bg="#ffffff",
    hover_border="#cbd5e1",
)

DARK_PALETTE = ThemePalette(
    dark_mode=True,
    map_style="carto-darkmatter",
    plotly_template="plotly_dark",
    paper_bg="rgba(0,0,0,0)",
    plot_bg="rgba(0,0,0,0)",
    font_color="#e6edf3",
    grid_color="#2d333b",
    border_color="#cbd5e1",
    suppressed_fill="#30363d",
    suppressed_line="#6e7681",
    hover_bg="#161b22",
    hover_border="#484f58",
)

_DARK_CSS = """
<style>
    :root {
        color-scheme: dark;
    }
    html, body,
    [data-testid="stAppViewContainer"],
    [data-testid="stHeader"],
    [data-testid="stBottom"] {
        background-color: #0e1117 !important;
        color: #e6edf3 !important;
    }
    /* Header toolbar, 3-dot Main Menu button, and collapsed/expanded sidebar buttons */
    [data-testid="stHeader"] button,
    [data-testid="stToolbar"] button,
    [data-testid="stMainMenu"] button,
    [data-testid="stMainMenuButton"],
    [data-testid="stToolbarActionButton"],
    [data-testid="stExpandSidebarButton"],
    [data-testid="stSidebarCollapseButton"] {
        background-color: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 6px !important;
        color: #e6edf3 !important;
    }
    [data-testid="stHeader"] button:hover,
    [data-testid="stMainMenuButton"]:hover,
    [data-testid="stExpandSidebarButton"]:hover,
    [data-testid="stSidebarCollapseButton"]:hover {
        background-color: #21262d !important;
        border-color: #484f58 !important;
    }
    [data-testid="stHeader"] button *,
    [data-testid="stToolbar"] button *,
    [data-testid="stMainMenu"] button *,
    [data-testid="stMainMenuButton"] *,
    [data-testid="stExpandSidebarButton"] *,
    [data-testid="stSidebarCollapseButton"] * {
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
    }
    [data-testid="stHeader"] svg,
    [data-testid="stHeader"] svg *,
    [data-testid="stToolbar"] svg,
    [data-testid="stMainMenu"] svg,
    [data-testid="stExpandSidebarButton"] svg,
    [data-testid="stSidebarCollapseButton"] svg {
        fill: #e6edf3 !important;
        color: #e6edf3 !important;
    }
    /* Main Menu open popover list */
    [data-testid="stMainMenuPopover"],
    [data-testid="stMainMenuPopover"] *,
    [data-testid="stMainMenuList"],
    [data-testid="stMainMenuItem"] {
        background-color: #1f242d !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        border-color: #30363d !important;
    }
    [data-testid="stMainMenuItem"]:hover,
    [data-testid="stMainMenuItem"]:hover * {
        background-color: #2d3542 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    [data-testid="stSidebar"] {
        background-color: #161b22 !important;
        border-right: 1px solid #30363d !important;
    }
    [data-testid="stSidebar"] *,
    [data-testid="stSidebarNav"] span {
        color: #e6edf3 !important;
    }
    /* Alert banners (st.warning, st.info, st.error, st.success) */
    [data-testid="stAlert"],
    [data-testid="stAlertContainer"] {
        background-color: #1c2331 !important;
        border: 1px solid #3b4659 !important;
        border-left: 4px solid #e05a47 !important;
        border-radius: 8px !important;
        color: #e6edf3 !important;
    }
    [data-testid="stAlertContainer"] *,
    [data-testid="stAlertContent"] *,
    [data-testid="stAlertTitle"] * {
        background-color: transparent !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
    }
    [data-testid="stAlertDynamicIcon"] svg {
        fill: #f59e0b !important;
        color: #f59e0b !important;
    }
    /* Inline code pills inside markdown & alerts */
    code {
        background-color: #21262d !important;
        color: #f0f6fc !important;
        border: 1px solid #30363d !important;
        border-radius: 4px !important;
        padding: 1px 5px !important;
    }
    /* KPI Metric cards & delta badges */
    [data-testid="stMetric"] {
        background-color: #161b22 !important;
        border: 1px solid #30363d !important;
        border-radius: 8px !important;
        padding: 12px 14px !important;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] *,
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] * {
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
    }
    [data-testid="stMetricDelta"],
    [data-testid="stMetricDelta"] > div {
        background-color: #21262d !important;
        border: 1px solid #30363d !important;
        border-radius: 6px !important;
        padding: 2px 8px !important;
        width: fit-content !important;
    }
    [data-testid="stMetricDelta"] *,
    [data-testid="stMetricDelta"] svg {
        background-color: transparent !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        fill: #e6edf3 !important;
    }
    .stMarkdown, .stCaption, h1, h2, h3, h4, p, li, label, summary,
    button[data-baseweb="tab"] * {
        color: #e6edf3 !important;
    }
    /* Streamlit 1.68 closed Selectbox & MultiSelect control bars */
    [data-testid="stSelectbox"] div:has(input),
    [data-testid="stSelectbox"] div:has(input) div,
    [data-testid="stSelectbox"] div:has(input) button,
    [data-testid="stSelectbox"] input,
    [data-testid="stMultiSelect"] div:has([data-testid="stMultiSelectTagsContainer"]),
    [data-testid="stMultiSelectTagsContainer"],
    [data-testid="stMultiSelect"] input {
        background-color: #1f242d !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        border-color: #30363d !important;
    }
    [data-testid="stSelectbox"] svg,
    [data-testid="stMultiSelect"] svg {
        fill: #e6edf3 !important;
        color: #e6edf3 !important;
    }
    /* Selected municipality tag pills inside MultiSelect */
    [data-testid="stMultiSelectTagsContainer"] [role="group"] > * {
        background-color: #30363d !important;
        border: 1px solid #484f58 !important;
        border-radius: 6px !important;
    }
    [data-testid="stMultiSelectTagsContainer"] [role="group"] > * * {
        background-color: transparent !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    /* Streamlit 1.68 React Aria open dropdown popovers (Selectbox & MultiSelect) */
    [data-testid="stSelectboxVirtualDropdown"],
    [data-testid="stSelectboxVirtualDropdown"] *,
    [data-testid="stMultiSelectDropdown"],
    [data-testid="stMultiSelectDropdown"] * {
        background-color: #1f242d !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        border-color: #30363d !important;
    }
    [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover,
    [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover *,
    [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"],
    [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"] *,
    [data-testid="stSelectboxVirtualDropdown"] [data-focused="true"],
    [data-testid="stSelectboxVirtualDropdown"] [data-focused="true"] *,
    [data-testid="stMultiSelectDropdown"] [role="option"]:hover,
    [data-testid="stMultiSelectDropdown"] [role="option"]:hover *,
    [data-testid="stMultiSelectDropdown"] [role="option"][aria-selected="true"],
    [data-testid="stMultiSelectDropdown"] [role="option"][aria-selected="true"] *,
    [data-testid="stMultiSelectDropdown"] [data-focused="true"],
    [data-testid="stMultiSelectDropdown"] [data-focused="true"] * {
        background-color: #2d3542 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }
    /* Expanders (header bar + expanded body) */
    [data-testid="stExpander"],
    [data-testid="stExpander"] details,
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary:hover,
    [data-testid="stExpanderDetails"] {
        background-color: #161b22 !important;
        color: #e6edf3 !important;
        border-color: #30363d !important;
    }
    [data-testid="stExpander"] summary *,
    [data-testid="stExpander"] summary svg {
        background-color: transparent !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        fill: #e6edf3 !important;
    }
    /* HTML5 <canvas> DataFrame grid (flips white cells to #171717 & dark text to light) */
    [data-testid="stDataFrame"] {
        filter: invert(0.91) hue-rotate(180deg) !important;
        border-radius: 8px !important;
    }
    /* Secondary & download buttons */
    [data-testid="stDownloadButton"] button,
    button[kind="secondary"] {
        background-color: #1f242d !important;
        color: #e6edf3 !important;
        -webkit-text-fill-color: #e6edf3 !important;
        border-color: #30363d !important;
    }
</style>
"""

_LIGHT_CARD_CSS = """
<style>
    [data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 12px 14px;
    }
</style>
"""


def _sync_dark_mode() -> None:
    st.session_state["_dark_mode"] = st.session_state["ui_dark_mode_toggle"]


def render_sidebar_theme() -> ThemePalette:
    """Render persistent sidebar Dark Mode toggle and apply page CSS."""
    if "_dark_mode" not in st.session_state:
        st.session_state["_dark_mode"] = False

    st.sidebar.markdown("### Display")
    st.sidebar.toggle(
        "Dark mode",
        value=bool(st.session_state["_dark_mode"]),
        key="ui_dark_mode_toggle",
        on_change=_sync_dark_mode,
        help="Switch maps (Carto Positron / Darkmatter), charts, and page surfaces.",
    )
    st.sidebar.divider()

    is_dark = bool(st.session_state["_dark_mode"])
    st.markdown(_DARK_CSS if is_dark else _LIGHT_CARD_CSS, unsafe_allow_html=True)
    return DARK_PALETTE if is_dark else LIGHT_PALETTE


def select_single_municipality(
    munis_df: pd.DataFrame,
    default_code: str = "GM0599",
    label: str = "Municipality",
    allow_all: bool = False,
) -> str | None:
    """Render a municipality dropdown returning GMxxxx (or None when 'All')."""
    options: list[str] = list(munis_df["municipality_code"])
    name_lookup = dict(
        zip(
            munis_df["municipality_code"],
            munis_df["municipality_name"],
            strict=False,
        )
    )

    if allow_all:
        all_token = "__ALL__"
        full_options = [all_token, *options]
        chosen = st.sidebar.selectbox(
            label,
            options=full_options,
            index=0,
            format_func=lambda c: (
                f"All {len(munis_df)} Dutch municipalities"
                if c == all_token
                else f"{name_lookup.get(c, c)} ({c})"
            ),
        )
        return None if chosen == all_token else chosen

    default_idx = options.index(default_code) if default_code in options else 0
    return st.sidebar.selectbox(
        label,
        options=options,
        index=default_idx,
        format_func=lambda c: f"{name_lookup.get(c, c)} ({c})",
    )


def render_sidebar_footer() -> None:
    """Render standard CC-BY 4.0 data attribution in the sidebar."""
    st.sidebar.divider()
    st.sidebar.caption(
        "**Sources:** CBS StatLine (83625NED, *Kerncijfers* 2019-2025) & "
        "PDOK *Wijk- en Buurtkaart 2025* (CC-BY 4.0). "
        "Ratios divide property prices/WOZ by CBS personal income per recipient."
    )
