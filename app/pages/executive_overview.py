"""Executive overview page — Phase 4."""

import math
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.layout import render_page_header
from app.components.metrics import KpiMetric, render_metric_row
from app.utils.charts import (
    COLORBLIND_PALETTE,
    PRIMARY_ACCENT,
    render_plotly_chart,
)
from app.utils.data_loader import load_aggregate, load_metadata


def _format_int(value: Any) -> str:
    return f"{int(value):,}"


def _format_pct(numerator: float, denominator: float) -> str:
    if denominator <= 0:
        return "0.0%"
    return f"{(numerator / denominator) * 100:.1f}%"


def _build_daily_starts_chart(daily_df: pd.DataFrame) -> go.Figure:
    """Plot daily event starts with explicit gaps for unobserved dates."""
    df = daily_df.copy()
    df["TimeBinStart"] = pd.to_datetime(df["TimeBinStart"])
    df = df.sort_values("TimeBinStart")

    # Never plot unobserved dates as zero activity
    has_report = df["HasSourceReport"].fillna(False).astype(bool)
    df["PlotEventStarts"] = df["EventStartCount"].where(has_report, other=None)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["TimeBinStart"],
            y=df["PlotEventStarts"],
            mode="lines",
            name="Event starts (observed dates)",
            line={"color": PRIMARY_ACCENT, "width": 2},
            connectgaps=False,
            hovertemplate=(
                "<b>%{x|%Y-%m-%d}</b><br>"
                "Event starts: %{y:,.0f}<extra></extra>"
            ),
        )
    )

    # Shade contiguous unobserved date ranges
    gap_mask = ~has_report
    if gap_mask.any():
        gap_starts = df.loc[gap_mask & ~gap_mask.shift(1, fill_value=False), "TimeBinStart"]
        gap_ends = df.loc[gap_mask & ~gap_mask.shift(-1, fill_value=False), "TimeBinStart"]
        for start, end in zip(gap_starts, gap_ends):
            span_days = (end - start).days + 1
            if span_days >= 7:
                fig.add_vrect(
                    x0=start,
                    x1=end + pd.Timedelta(days=1),
                    fillcolor="rgba(230, 159, 0, 0.14)",
                    line_width=0,
                    annotation_text="No source reports",
                    annotation_position="top left",
                    annotation_font={"size": 10, "color": COLORBLIND_PALETTE[1]},
                )

    fig.update_layout(
        title="Daily Event Starts (Gaps = Unobserved Dates)",
        xaxis_title="Date",
        yaxis_title="Recorded event starts",
        height=360,
        showlegend=False,
    )
    return fig


def _build_hourly_profile_chart(hourly_df: pd.DataFrame) -> go.Figure:
    """Plot mean event starts per observed date by hour of day."""
    df = hourly_df.copy()
    has_report = df["HasSourceReport"].fillna(False).astype(bool)
    observed = df.loc[has_report].copy()

    if observed.empty:
        return go.Figure()

    observed_days_per_hour = (
        observed.groupby("Hour")["EventDate"].nunique().rename("ObservedDays")
    )
    hourly_sum = observed.groupby("Hour")["EventStartCount"].sum().rename("TotalStarts")
    summary = (
        pd.concat([hourly_sum, observed_days_per_hour], axis=1)
        .reset_index()
        .sort_values("Hour")
    )
    summary["MeanStartsPerDay"] = summary["TotalStarts"] / summary["ObservedDays"].clip(lower=1)

    bar_colors = [
        COLORBLIND_PALETTE[1] if 9 <= int(h) <= 12 else PRIMARY_ACCENT
        for h in summary["Hour"]
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=summary["Hour"],
                y=summary["MeanStartsPerDay"],
                marker_color=bar_colors,
                hovertemplate=(
                    "<b>Hour %{x:02d}:00</b><br>"
                    "Mean starts / observed day: %{y:,.0f}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title="Hourly Profile (Mean Starts per Observed Day)",
        xaxis_title="Hour of day (source local time)",
        yaxis_title="Mean event starts",
        xaxis={"dtick": 2},
        height=360,
        showlegend=False,
    )
    return fig


def _build_concentration_curve(spatial_df: pd.DataFrame) -> tuple[go.Figure, int, float]:
    """Plot cumulative share of endpoint observations across ranked 0.1° cells."""
    df = spatial_df.copy()
    df["TotalEndpoints"] = (
        df["StartEndpointCount"].fillna(0) + df["EndEndpointCount"].fillna(0)
    )
    df = df.sort_values("TotalEndpoints", ascending=False).reset_index(drop=True)
    df["Rank"] = df.index + 1

    total_endpoints = float(df["TotalEndpoints"].sum())
    df["CumulativeSharePct"] = (
        df["TotalEndpoints"].cumsum() / total_endpoints * 100.0
        if total_endpoints > 0
        else 0.0
    )

    top_1pct_count = max(1, math.ceil(len(df) * 0.01))
    top_1pct_share = float(df.iloc[top_1pct_count - 1]["CumulativeSharePct"])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["Rank"],
            y=df["CumulativeSharePct"],
            mode="lines",
            name="Cumulative endpoint share",
            line={"color": COLORBLIND_PALETTE[2], "width": 2.5},
            hovertemplate=(
                "Top %{x:,} cells<br>"
                "Cumulative share: %{y:.1f}%<extra></extra>"
            ),
        )
    )
    fig.add_vline(
        x=top_1pct_count,
        line_dash="dash",
        line_color=COLORBLIND_PALETTE[1],
        annotation_text=f"Top 1% ({top_1pct_count} cells): {top_1pct_share:.1f}%",
        annotation_position="bottom right",
        annotation_font={"color": COLORBLIND_PALETTE[1], "size": 11},
    )
    fig.update_layout(
        title="Spatial Concentration (0.1° Grid Cells, Ranked)",
        xaxis_title="Ranked non-empty cells (highest to lowest)",
        yaxis_title="Cumulative % of endpoint observations",
        yaxis={"range": [0, 102]},
        height=340,
        showlegend=False,
    )
    return fig, top_1pct_count, top_1pct_share


def render() -> None:
    render_page_header(
        "Executive Overview",
        "Record-based summary of observed GSM low-signal events (Signal GSM < 30%). "
        "Zero or missing events never establish healthy network coverage.",
    )

    metadata = load_metadata()
    totals = metadata.get("validation_totals", {})

    daily_df = load_aggregate(
        "temporal_daily.parquet",
        columns=("TimeBinStart", "EventStartCount", "HasSourceReport"),
    )
    hourly_df = load_aggregate(
        "temporal_hourly.parquet",
        columns=("EventDate", "Hour", "EventStartCount", "HasSourceReport"),
    )
    spatial_df = load_aggregate(
        "spatial_cell_summary.csv",
        columns=("CellId", "StartEndpointCount", "EndEndpointCount"),
    )
    coord_anom_df = load_aggregate("coordinate_anomaly_summary.csv")
    interval_qual_df = load_aggregate("interval_quality_summary.csv")

    input_records = int(totals.get("input_records", metadata.get("input_record_count", 0)))
    source_reports = int(totals.get("source_reports", metadata.get("input_file_count", 0)))
    observed_dates = int(totals.get("observed_start_dates", daily_df["HasSourceReport"].sum()))
    grid_cells = int(totals.get("grid_cells", len(spatial_df)))
    start_endpoints = int(totals.get("grid_start_endpoints", spatial_df["StartEndpointCount"].sum()))
    end_endpoints = int(totals.get("grid_end_endpoints", spatial_df["EndEndpointCount"].sum()))
    overlap_seconds = float(totals.get("valid_interval_overlap_seconds", 0.0))
    overlap_hours = overlap_seconds / 3600.0

    conc_fig, top_1pct_count, top_1pct_share = _build_concentration_curve(spatial_df)

    # KPI Row
    render_metric_row(
        [
            KpiMetric(
                label="Recorded Events",
                value=_format_int(input_records),
                delta=f"{_format_int(source_reports)} source reports",
                help_text="Total event-triggered records in the engineered Parquet dataset. Not unique devices or outages.",
            ),
            KpiMetric(
                label="Observed Dates",
                value=_format_int(observed_dates),
                delta="Mar 2023 – Mar 2024",
                help_text="Distinct calendar dates with at least one source report. Oct–Nov 2023 contain no observed reports.",
            ),
            KpiMetric(
                label="Active 0.1° Cells",
                value=_format_int(grid_cells),
                delta=f"Top {top_1pct_count} hold {top_1pct_share:.1f}%",
                help_text="Non-empty 0.1-degree grid cells (not equal-area). Top 1% share is based on combined start + end endpoints.",
            ),
            KpiMetric(
                label="Start Coordinates",
                value=_format_pct(start_endpoints, input_records),
                delta=f"End: {_format_pct(end_endpoints, input_records)}",
                help_text="Share of records with valid start coordinates vs. valid end coordinates. Partial records are retained for temporal views.",
            ),
            KpiMetric(
                label="Summed Overlap",
                value=f"{overlap_hours:,.0f} h",
                help_text="Sum of valid positive interval overlaps across records. Because events can overlap, this is NOT unique outage time.",
            ),
        ]
    )

    st.markdown("---")

    # Row 1: Temporal Overview
    col_daily, col_hourly = st.columns((1.55, 1.0))
    with col_daily:
        render_plotly_chart(
            _build_daily_starts_chart(daily_df),
            key="overview_daily_starts",
        )
    with col_hourly:
        render_plotly_chart(
            _build_hourly_profile_chart(hourly_df),
            key="overview_hourly_profile",
        )

    # Row 2: Spatial Concentration & Reliability Snapshot
    col_spatial, col_quality = st.columns((1.15, 1.0))
    with col_spatial:
        render_plotly_chart(conc_fig, key="overview_spatial_concentration")
    with col_quality:
        st.subheader("Data Quality & Safeguards")
        limitations = metadata.get("limitations", [])
        if limitations:
            with st.container(border=True):
                for item in limitations:
                    st.markdown(f"- {item}")

        with st.expander("Coordinate & Interval Summary Tables", expanded=False):
            st.caption("Coordinate anomalies (candidates for investigation)")
            st.dataframe(coord_anom_df, use_container_width=True, hide_index=True)
            st.caption("Interval quality summary")
            st.dataframe(interval_qual_df, use_container_width=True, hide_index=True)

    # Concise navigation guide
    st.markdown("### Where to Explore Next")
    st.markdown(
        "- **Spatial Intelligence** — Inspect geographic concentration, start vs. end endpoints, and DBSCAN clusters.\n"
        "- **Historical Explorer** — Filter across dates, weekdays, and hourly bins with exact overlap handling.\n"
        "- **Data Reliability** — Audit missing coordinates, anomalous records, and observation gaps.\n"
        "- **Event Explorer** — Investigate filtered event-level patterns and quality flags."
    )