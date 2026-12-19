"""Shared Plotly styling and rendering utilities."""

from typing import Optional

import plotly.graph_objects as go
import streamlit as st


COLORBLIND_PALETTE = (
    "#56B4E9",
    "#E69F00",
    "#009E73",
    "#CC79A7",
    "#F0E442",
    "#D55E00",
    "#0072B2",
    "#999999",
)

NAVY_BACKGROUND = "#0B1220"
PANEL_BACKGROUND = "#131D2B"
PRIMARY_ACCENT = "#56B4E9"


def apply_plotly_theme(
    figure: go.Figure,
    title: Optional[str] = None,
) -> go.Figure:
    """Apply consistent dark styling and readable chart spacing."""
    figure.update_layout(
        template="plotly_dark",
        title=title,
        paper_bgcolor=NAVY_BACKGROUND,
        plot_bgcolor=PANEL_BACKGROUND,
        font={"color": "#E8EEF4", "family": "Arial, sans-serif"},
        colorway=list(COLORBLIND_PALETTE),
        margin={"l": 24, "r": 24, "t": 56, "b": 24},
        legend={"bgcolor": "rgba(19, 29, 43, 0.8)"},
    )
    figure.update_xaxes(gridcolor="#263548", zerolinecolor="#40536A")
    figure.update_yaxes(gridcolor="#263548", zerolinecolor="#40536A")
    return figure


def render_plotly_chart(
    figure: go.Figure,
    key: Optional[str] = None,
) -> None:
    st.plotly_chart(
        apply_plotly_theme(figure),
        use_container_width=True,
        key=key,
        config={"displayModeBar": False, "responsive": True},
    )
