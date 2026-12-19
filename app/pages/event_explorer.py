"""Event explorer page — Phase 8."""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.layout import render_empty_state, render_page_header
from app.components.metrics import KpiMetric, render_metric_row
from app.utils.charts import COLORBLIND_PALETTE, PRIMARY_ACCENT, render_plotly_chart
from app.utils.data_loader import load_aggregate, load_metadata


def _format_int(value: Any) -> str:
    return f"{int(value):,}"


def _build_event_value_bar(df: pd.DataFrame) -> go.Figure:
    """Bar chart of filtered raw EventValue counts (unconfirmed unit)."""
    agg = (
        df.groupby("EventValue", dropna=False)["EventCount"]
        .sum()
        .reset_index()
        .sort_values("EventValue", na_position="last")
    )
    labels = agg["EventValue"].apply(
        lambda v: "Missing / Non-numeric" if pd.isna(v) else f"{v:g}"
    )

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=agg["EventCount"],
                marker_color=PRIMARY_ACCENT,
                hovertemplate=(
                    "<b>EventValue: %{x}</b><br>"
                    "Recorded events: %{y:,.0f}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title="Raw EventValue Distribution (Unit Unconfirmed)",
        xaxis_title="Raw EventValue (not confirmed signal strength)",
        yaxis_title="Recorded event count",
        height=360,
        showlegend=False,
    )
    return fig


def _build_event_value_daily_chart(df: pd.DataFrame) -> go.Figure:
    """Daily event count trend for the currently filtered EventValue slice."""
    agg = (
        df.groupby("EventDate")["EventCount"]
        .sum()
        .reset_index()
        .sort_values("EventDate")
    )
    fig = go.Figure(
        data=[
            go.Scatter(
                x=agg["EventDate"],
                y=agg["EventCount"],
                mode="lines",
                line={"color": COLORBLIND_PALETTE[2], "width": 1.8},
                hovertemplate=(
                    "<b>%{x|%Y-%m-%d}</b><br>"
                    "Filtered events: %{y:,.0f}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title="Daily Count for Filtered EventValue Slice",
        xaxis_title="Date",
        yaxis_title="Recorded event count",
        height=360,
        showlegend=False,
    )
    return fig


def _build_cell_daily_chart(cell_df: pd.DataFrame, cell_id: str) -> go.Figure:
    """Daily start vs. end endpoints for one selected 0.1° grid cell."""
    df = cell_df.sort_values("EventDate")
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df["EventDate"],
            y=df["StartEndpointCount"],
            name="Start endpoints",
            marker_color=PRIMARY_ACCENT,
            hovertemplate="<b>%{x|%Y-%m-%d}</b><br>Start endpoints: %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["EventDate"],
            y=df["EndEndpointCount"],
            name="End endpoints",
            marker_color=COLORBLIND_PALETTE[1],
            hovertemplate="<b>%{x|%Y-%m-%d}</b><br>End endpoints: %{y:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        barmode="group",
        title=f"Daily Endpoints for 0.1° Cell {cell_id}",
        xaxis_title="Date",
        yaxis_title="Endpoint count",
        height=320,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    return fig


def render() -> None:
    render_page_header(
        "Event Explorer",
        "Inspect raw EventValue distributions and privacy-safe 0.1-degree cell "
        "activity across dates without loading raw records or exact coordinates.",
    )

    metadata = load_metadata()
    ev_daily = load_aggregate(
        "event_value_daily.parquet",
        columns=("EventDate", "EventValueStatus", "EventValue", "EventCount"),
    ).copy()
    ev_daily["EventDate"] = pd.to_datetime(ev_daily["EventDate"]).dt.date
    ev_daily["EventValueNumeric"] = pd.to_numeric(ev_daily["EventValue"], errors="coerce")

    cell_daily = load_aggregate(
        "spatial_cell_daily.parquet",
        columns=(
            "EventDate",
            "CellId",
            "EventCount",
            "StartEndpointCount",
            "EndEndpointCount",
            "RecordedDurationCount",
            "RecordedDurationSumSeconds",
        ),
    ).copy()
    cell_daily["EventDate"] = pd.to_datetime(cell_daily["EventDate"]).dt.date

    min_date = ev_daily["EventDate"].min()
    max_date = ev_daily["EventDate"].max()
    status_options = sorted(ev_daily["EventValueStatus"].dropna().astype(str).unique().tolist())

    # Controls
    with st.container(border=True):
        c1, c2, c3 = st.columns((1.2, 1.0, 1.2))
        with c1:
            date_range = st.date_input(
                "Date range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
            )
        with c2:
            selected_statuses = st.multiselect(
                "EventValueStatus",
                options=status_options,
                default=status_options,
            )
        with c3:
            numeric_vals = ev_daily["EventValueNumeric"].dropna()
            ev_min = int(numeric_vals.min()) if not numeric_vals.empty else 0
            ev_max = int(numeric_vals.max()) if not numeric_vals.empty else 29
            val_range = st.slider(
                "Raw EventValue range (numeric rows)",
                min_value=ev_min,
                max_value=ev_max,
                value=(ev_min, ev_max),
                help="Filters numeric EventValue records only. Unit is unconfirmed.",
            )

    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = date_range
    else:
        start_date = end_date = (
            date_range if not isinstance(date_range, (tuple, list)) else date_range[0]
        )

    mask = (
        (ev_daily["EventDate"] >= start_date)
        & (ev_daily["EventDate"] <= end_date)
        & (ev_daily["EventValueStatus"].astype(str).isin(selected_statuses))
        & (
            ev_daily["EventValueNumeric"].isna()
            | ev_daily["EventValueNumeric"].between(val_range[0], val_range[1])
        )
    )
    ev_filt = ev_daily.loc[mask].copy()

    if ev_filt.empty:
        render_empty_state(
            "No matching records",
            "Broaden the date range, EventValueStatus, or raw EventValue slider.",
        )
        return

    # KPI calculations
    total_filtered = int(ev_filt["EventCount"].sum())
    missing_count = int(ev_filt.loc[ev_filt["EventValueNumeric"].isna(), "EventCount"].sum())
    numeric_agg = (
        ev_filt.dropna(subset=["EventValueNumeric"])
        .groupby("EventValueNumeric")["EventCount"]
        .sum()
    )
    dominant_val = f"{numeric_agg.idxmax():g}" if not numeric_agg.empty else "N/A"
    dominant_share = (
        f"{(numeric_agg.max() / max(total_filtered, 1)) * 100:.1f}%"
        if not numeric_agg.empty
        else "0.0%"
    )

    cell_filt = cell_daily.loc[
        (cell_daily["EventDate"] >= start_date) & (cell_daily["EventDate"] <= end_date)
    ]
    active_cells_in_range = int(cell_filt["CellId"].nunique())
    dur_count = float(cell_filt["RecordedDurationCount"].sum())
    dur_sum = float(cell_filt["RecordedDurationSumSeconds"].sum())
    mean_dur = dur_sum / dur_count if dur_count > 0 else 0.0

    render_metric_row(
        [
            KpiMetric(
                label="Filtered Events",
                value=_format_int(total_filtered),
                help_text="Total recorded events matching the date, status, and raw EventValue filters.",
            ),
            KpiMetric(
                label="Dominant EventValue",
                value=dominant_val,
                delta=f"{dominant_share} of filtered",
                help_text="Most frequent raw EventValue in the filtered slice (unit unconfirmed).",
            ),
            KpiMetric(
                label="Missing / Non-numeric",
                value=_format_int(missing_count),
                help_text="Records with missing or non-numeric EventValue within the selected filters.",
            ),
            KpiMetric(
                label="Active 0.1° Cells",
                value=_format_int(active_cells_in_range),
                help_text="Distinct 0.1-degree grid cells with recorded endpoints in this date range.",
            ),
            KpiMetric(
                label="Mean Duration",
                value=f"{mean_dur:,.1f} s" if dur_count > 0 else "N/A",
                help_text="Mean recorded duration across start-assigned cell records in this date range. Not unique outage time.",
            ),
        ]
    )

    st.markdown("---")

    # EventValue charts
    col_bar, col_trend = st.columns((1.1, 1.1))
    with col_bar:
        render_plotly_chart(
            _build_event_value_bar(ev_filt),
            key="explorer_ev_bar",
        )
    with col_trend:
        render_plotly_chart(
            _build_event_value_daily_chart(ev_filt),
            key="explorer_ev_daily",
        )

    # Privacy-safe cell drill-down
    st.markdown("### Grid Cell Drill-Down (0.1° Aggregated)")
    top_cells = (
        cell_filt.groupby("CellId")["EventCount"]
        .sum()
        .sort_values(ascending=False)
        .head(50)
        .index.astype(str)
        .tolist()
    )
    if top_cells:
        selected_cell = st.selectbox(
            "Select a cell (top 50 by start events in date range)",
            options=top_cells,
        )
        one_cell_df = cell_filt.loc[cell_filt["CellId"].astype(str) == selected_cell]
        render_plotly_chart(
            _build_cell_daily_chart(one_cell_df, selected_cell),
            key="explorer_cell_daily",
        )
        with st.expander("View Selected Cell Daily Records", expanded=False):
            st.dataframe(
                one_cell_df.sort_values("EventDate"),
                width="stretch",
                hide_index=True,
            )
    else:
        render_empty_state(
            "No cell records in date range",
            "Select a wider date range to inspect cell-level daily endpoints.",
        )

    # Safeguard notice
    ev_meta = metadata.get("event_value", {})
    with st.container(border=True):
        st.markdown("**Event Explorer Safeguards**")
        st.markdown(
            f"- **Unconfirmed unit:** {ev_meta.get('unit', 'Display as raw EventValue only.')}\n"
            "- **Privacy-safe aggregation:** Individual event rows and exact coordinates are intentionally excluded from this view.\n"
            "- **No device identity:** Multiple records in the same cell or value bin cannot be attributed to a single device."
        )

    with st.expander("View Filtered EventValue Table", expanded=False):
        summary_table = (
            ev_filt.groupby(["EventValueStatus", "EventValue"], dropna=False)["EventCount"]
            .sum()
            .reset_index()
            .sort_values("EventCount", ascending=False)
        )
        st.dataframe(summary_table, width="stretch", hide_index=True)