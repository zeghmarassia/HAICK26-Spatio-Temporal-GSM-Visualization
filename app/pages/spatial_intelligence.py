"""Spatial intelligence page — Phase 5."""

import math
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.layout import render_empty_state, render_page_header
from app.components.metrics import KpiMetric, render_metric_row
from app.utils.charts import COLORBLIND_PALETTE, PRIMARY_ACCENT, render_plotly_chart
from app.utils.data_loader import load_aggregate
from app.utils.maps import build_cell_map


def _format_int(value: Any) -> str:
    return f"{int(value):,}"


def _build_start_end_scatter(df: pd.DataFrame) -> go.Figure:
    """Compare valid start vs. end endpoint counts per 0.1° cell."""
    plot_df = df.copy()
    max_val = float(
        max(
            plot_df["StartEndpointCount"].max(),
            plot_df["EndEndpointCount"].max(),
            1.0,
        )
    )

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=plot_df["StartEndpointCount"],
            y=plot_df["EndEndpointCount"],
            mode="markers",
            name="0.1° grid cells",
            marker={
                "size": 7,
                "color": PRIMARY_ACCENT,
                "opacity": 0.72,
            },
            customdata=np.column_stack(
                (plot_df["CellId"].astype(str), plot_df["ObservedDateCount"])
            ),
            hovertemplate=(
                "<b>Cell %{customdata[0]}</b><br>"
                "Start endpoints: %{x:,.0f}<br>"
                "End endpoints: %{y:,.0f}<br>"
                "Observed dates: %{customdata[1]:,.0f}"
                "<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[0, max_val],
            y=[0, max_val],
            mode="lines",
            name="Equal start & end (y = x)",
            line={"color": COLORBLIND_PALETTE[1], "dash": "dash", "width": 1.5},
            hoverinfo="skip",
        )
    )
    fig.update_layout(
        title="Start vs. End Endpoints per Cell",
        xaxis_title="Valid start endpoint count",
        yaxis_title="Valid end endpoint count",
        height=380,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    return fig


def _build_top_cells_chart(df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Horizontal bar chart of top-N cells by combined endpoint observations."""
    top = df.sort_values("TotalEndpoints", ascending=False).head(top_n).copy()
    top = top.sort_values("TotalEndpoints", ascending=True)
    labels = top["CellId"].astype(str)

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=labels,
            x=top["StartEndpointCount"],
            name="Start endpoints",
            orientation="h",
            marker_color=PRIMARY_ACCENT,
            hovertemplate="<b>Cell %{y}</b><br>Start endpoints: %{x:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=top["EndEndpointCount"],
            name="End endpoints",
            orientation="h",
            marker_color=COLORBLIND_PALETTE[1],
            hovertemplate="<b>Cell %{y}</b><br>End endpoints: %{x:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        barmode="stack",
        title=f"Top {len(top)} Cells by Endpoint Observations",
        xaxis_title="Combined start + end endpoint count",
        yaxis_title="Grid Cell ID (0.1°)",
        height=380,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    return fig


def render() -> None:
    render_page_header(
        "Spatial Intelligence",
        "Explore low-signal event concentration and recorded durations across "
        "the existing 0.1-degree grid. Empty cells do not establish healthy coverage.",
    )

    df = load_aggregate("spatial_cell_summary.csv").copy()
    df["TotalEndpoints"] = (
        df["StartEndpointCount"].fillna(0) + df["EndEndpointCount"].fillna(0)
    )
    df["EndMinusStart"] = (
        df["EndEndpointCount"].fillna(0) - df["StartEndpointCount"].fillna(0)
    )

    # Controls
    with st.container(border=True):
        c1, c2, c3 = st.columns((1.4, 1.0, 1.0))
        with c1:
            view_mode = st.selectbox(
                "Map encoding",
                options=(
                    "Bivariate: Event Count × Median Duration",
                    "Bivariate: Event Count × Mean Duration",
                    "Event Frequency (Start Events)",
                    "Endpoint Balance (End − Start)",
                ),
                help="Bubble size encodes frequency; color encodes the selected metric using a colorblind-safe Cividis scale.",
            )
        with c2:
            subset_mode = st.selectbox(
                "Cell focus",
                options=(
                    "All matching cells",
                    "Top 10% by endpoints",
                    "Top 1% (high-concentration)",
                ),
            )
        with c3:
            max_events = int(df["EventCount"].max())
            min_events = st.number_input(
                "Minimum start events per cell",
                min_value=0,
                max_value=max_events,
                value=0,
                step=100,
            )

    filtered = df.loc[df["EventCount"] >= min_events].copy()
    if subset_mode == "Top 10% by endpoints" and not filtered.empty:
        keep_n = max(1, math.ceil(len(filtered) * 0.10))
        filtered = filtered.sort_values("TotalEndpoints", ascending=False).head(keep_n)
    elif subset_mode == "Top 1% (high-concentration)" and not filtered.empty:
        keep_n = max(1, math.ceil(len(filtered) * 0.01))
        filtered = filtered.sort_values("TotalEndpoints", ascending=False).head(keep_n)

    if filtered.empty:
        render_empty_state(
            "No cells match these filters",
            "Lower the minimum start-event threshold or broaden the cell focus to view spatial data.",
        )
        return

    # Determine map columns
    if view_mode == "Bivariate: Event Count × Median Duration":
        color_col, size_col = "MedianRecordedDurationSeconds", "EventCount"
    elif view_mode == "Bivariate: Event Count × Mean Duration":
        color_col, size_col = "MeanRecordedDurationSeconds", "EventCount"
    elif view_mode == "Endpoint Balance (End − Start)":
        color_col, size_col = "EndMinusStart", "TotalEndpoints"
    else:
        color_col, size_col = "EventCount", "EventCount"

    # Drop rows with non-finite values for the selected map encoding
    map_df = filtered.copy()
    for col in ("LongitudeCenter", "LatitudeCenter", color_col, size_col):
        map_df[col] = pd.to_numeric(map_df[col], errors="coerce")
    finite_mask = np.isfinite(
        map_df[["LongitudeCenter", "LatitudeCenter", color_col, size_col]].to_numpy(dtype=float)
    ).all(axis=1)
    map_df = map_df.loc[finite_mask & (map_df[size_col] >= 0)]

    # KPI Row
    total_all_endpoints = float(df["TotalEndpoints"].sum())
    displayed_endpoints = float(filtered["TotalEndpoints"].sum())
    endpoint_share = (
        (displayed_endpoints / total_all_endpoints) * 100.0
        if total_all_endpoints > 0
        else 0.0
    )
    median_cell_dur = filtered["MedianRecordedDurationSeconds"].median()

    render_metric_row(
        [
            KpiMetric(
                label="Displayed 0.1° Cells",
                value=_format_int(len(filtered)),
                delta=f"of {_format_int(len(df))} active",
                help_text="Non-empty 0.1-degree grid cells matching current filters. Cell areas vary with latitude.",
            ),
            KpiMetric(
                label="Endpoint Share",
                value=f"{endpoint_share:.1f}%",
                delta="of grid observations",
                help_text="Combined start + end endpoint observations in the displayed cells relative to all 4,034 active cells.",
            ),
            KpiMetric(
                label="Start Endpoints",
                value=_format_int(filtered["StartEndpointCount"].sum()),
                help_text="Valid start-coordinate observations in the displayed cells.",
            ),
            KpiMetric(
                label="End Endpoints",
                value=_format_int(filtered["EndEndpointCount"].sum()),
                help_text="Valid end-coordinate observations in the displayed cells.",
            ),
            KpiMetric(
                label="Median Cell Duration",
                value=f"{median_cell_dur:,.0f} s" if pd.notna(median_cell_dur) else "N/A",
                help_text="Median of cell-level median recorded durations. Summed durations are not unique outage time.",
            ),
        ]
    )

    st.markdown("---")

    # Main interactive map
    if map_df.empty:
        render_empty_state(
            "No finite values for selected map encoding",
            "Try switching to Event Frequency or lowering the filter threshold.",
        )
    else:
        st.caption(
            f"Showing {len(map_df):,} cells · Color: `{color_col}` · Size: `{size_col}` "
            "(Cividis colorblind-safe scale)"
        )
        map_fig = build_cell_map(
            map_df,
            color_column=color_col,
            size_column=size_col,
        )
        st.plotly_chart(
            map_fig,
            width="stretch",
            key="spatial_intelligence_map",
            config={"displayModeBar": True, "responsive": True},
        )

    # Secondary comparisons
    col_scatter, col_top = st.columns((1.0, 1.1))
    with col_scatter:
        render_plotly_chart(
            _build_start_end_scatter(filtered),
            key="spatial_start_end_scatter",
        )
    with col_top:
        render_plotly_chart(
            _build_top_cells_chart(filtered, top_n=15),
            key="spatial_top_cells_bar",
        )

    # Analytical caveats
    with st.container(border=True):
        st.markdown("**Spatial Interpretation Safeguards**")
        st.markdown(
            "- **Non-equal-area grid:** 0.1° cells shrink in east–west width at higher latitudes; avoid describing cell areas as identical.\n"
            "- **Start/end asymmetry:** ~21.1% of records lack a valid start coordinate while <0.2% lack an end coordinate; cells often sit above the `y = x` line.\n"
            "- **No trajectory inference:** There is no device ID; these maps show aggregated event endpoints, not device movement.\n"
            "- **Zero ≠ healthy:** Unmapped or empty areas indicate no recorded low-signal events in the dataset, not confirmed coverage quality."
        )

    # Inspectable table
    with st.expander("View Filtered Cell Summary Table", expanded=False):
        display_cols = [
            "CellId",
            "LongitudeCenter",
            "LatitudeCenter",
            "EventCount",
            "StartEndpointCount",
            "EndEndpointCount",
            "MedianRecordedDurationSeconds",
            "MeanRecordedDurationSeconds",
            "P90RecordedDurationSeconds",
            "ObservedDateCount",
        ]
        st.dataframe(
            filtered.sort_values("TotalEndpoints", ascending=False)[display_cols],
            width="stretch",
            hide_index=True,
        )