"""Data reliability page — Phase 7."""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.layout import render_page_header
from app.components.metrics import KpiMetric, render_metric_row
from app.utils.charts import COLORBLIND_PALETTE, PRIMARY_ACCENT, render_plotly_chart
from app.utils.data_loader import load_aggregate, load_metadata


def _format_int(value: Any) -> str:
    return f"{int(value):,}"


def _format_pct(numerator: float, denominator: float) -> str:
    if denominator <= 0:
        return "0.0%"
    return f"{(numerator / denominator) * 100:.2f}%"


def _build_missing_by_source_chart(src_df: pd.DataFrame, top_n: int = 20) -> go.Figure:
    """Plot top source files ranked by missing start-coordinate rate."""
    df = src_df.copy()
    denom = df["EventRecordCount"].clip(lower=1)
    df["MissingStartPct"] = (df["MissingStartCoordinateCount"] / denom) * 100.0
    top = df.sort_values("MissingStartPct", ascending=False).head(top_n).copy()
    top = top.sort_values("MissingStartPct", ascending=True)

    fig = go.Figure(
        data=[
            go.Bar(
                y=top["SourceFile"].astype(str),
                x=top["MissingStartPct"],
                orientation="h",
                marker_color=COLORBLIND_PALETTE[1],
                customdata=top[["MissingStartCoordinateCount", "EventRecordCount"]],
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    "Missing start: %{x:.2f}%<br>"
                    "Missing count: %{customdata[0]:,.0f} / %{customdata[1]:,.0f}"
                    "<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title=f"Top {len(top)} Source Files by Missing Start Coordinate %",
        xaxis_title="Missing start coordinates (%)",
        yaxis_title="Source file",
        height=400,
        showlegend=False,
    )
    return fig


def _build_coord_totals_chart(src_df: pd.DataFrame) -> go.Figure:
    """Compare aggregate missing and invalid coordinate counts."""
    labels = [
        "Missing Start",
        "Missing End",
        "Invalid Start",
        "Invalid End",
    ]
    values = [
        int(src_df["MissingStartCoordinateCount"].sum()),
        int(src_df["MissingEndCoordinateCount"].sum()),
        int(src_df["InvalidStartCoordinateCount"].sum()),
        int(src_df["InvalidEndCoordinateCount"].sum()),
    ]
    colors = [
        COLORBLIND_PALETTE[1],
        PRIMARY_ACCENT,
        COLORBLIND_PALETTE[5],
        COLORBLIND_PALETTE[3],
    ]
    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color=colors,
                hovertemplate="<b>%{x}</b><br>Records: %{y:,.0f}<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        title="Missing & Invalid Coordinate Counts (All Source Files)",
        xaxis_title="Coordinate issue category",
        yaxis_title="Record count",
        height=400,
        showlegend=False,
    )
    return fig


def _build_availability_strip(daily_df: pd.DataFrame) -> go.Figure:
    """Plot binary daily observation availability (Observed vs. Missing)."""
    df = daily_df.copy()
    df["TimeBinStart"] = pd.to_datetime(df["TimeBinStart"])
    df = df.sort_values("TimeBinStart")
    has_report = df["HasSourceReport"].fillna(False).astype(bool)
    status = has_report.astype(int)

    fig = go.Figure(
        data=go.Heatmap(
            x=df["TimeBinStart"],
            y=["Source reports"],
            z=[status.to_numpy()],
            colorscale=[
                [0.0, COLORBLIND_PALETTE[1]],
                [1.0, COLORBLIND_PALETTE[2]],
            ],
            zmin=0,
            zmax=1,
            showscale=False,
            customdata=[has_report.map({True: "Observed", False: "No source reports"}).to_numpy()],
            hovertemplate="<b>%{x|%Y-%m-%d}</b><br>Status: %{customdata}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Daily Observation Availability (Teal = Observed, Amber = No Source Reports)",
        xaxis_title="Calendar date",
        yaxis_title="",
        height=170,
    )
    return fig


def render() -> None:
    render_page_header(
        "Data Reliability",
        "Audit coordinate completeness, suspicious anomalies, interval quality, "
        "and observation gaps. Missing data is never evidence of healthy coverage.",
    )

    metadata = load_metadata()
    coord_anom_df = load_aggregate("coordinate_anomaly_summary.csv")
    coord_src_df = load_aggregate("coordinate_anomaly_by_source.csv")
    interval_qual_df = load_aggregate("interval_quality_summary.csv")
    validation_df = load_aggregate("validation_summary.csv")
    daily_df = load_aggregate(
        "temporal_daily.parquet",
        columns=("TimeBinStart", "HasSourceReport", "SourceReportCountOnDate"),
    )

    total_records = float(coord_src_df["EventRecordCount"].sum())
    missing_start = float(coord_src_df["MissingStartCoordinateCount"].sum())
    missing_end = float(coord_src_df["MissingEndCoordinateCount"].sum())
    invalid_start = float(coord_src_df["InvalidStartCoordinateCount"].sum())
    invalid_end = float(coord_src_df["InvalidEndCoordinateCount"].sum())

    observed_days = int(daily_df["HasSourceReport"].fillna(False).astype(bool).sum())
    unobserved_days = int(len(daily_df) - observed_days)

    passed_checks = int(validation_df["Passed"].fillna(False).astype(bool).sum())
    total_checks = int(len(validation_df))

    # KPI Row
    render_metric_row(
        [
            KpiMetric(
                label="Pipeline Checks",
                value=f"{passed_checks} / {total_checks}",
                delta="Passed" if passed_checks == total_checks else "Check failures",
                help_text="Automated consistency checks from Phase 2 validation_summary.csv.",
            ),
            KpiMetric(
                label="Missing Start Coords",
                value=_format_pct(missing_start, total_records),
                delta=f"{_format_int(missing_start)} records",
                help_text="Records without a valid start coordinate. Retained for temporal and end-coordinate analyses.",
            ),
            KpiMetric(
                label="Missing End Coords",
                value=_format_pct(missing_end, total_records),
                delta=f"{_format_int(missing_end)} records",
                help_text="Records without a valid end coordinate.",
            ),
            KpiMetric(
                label="Invalid Coords",
                value=_format_int(invalid_start + invalid_end),
                delta=f"S:{_format_int(invalid_start)} / E:{_format_int(invalid_end)}",
                help_text="Flagged malformed or invalid coordinate strings. Candidates for investigation, not confirmed GPS failures.",
            ),
            KpiMetric(
                label="Unobserved Dates",
                value=_format_int(unobserved_days),
                delta=f"{_format_int(observed_days)} observed",
                help_text="Calendar dates with no source reports (including Oct–Nov 2023). Never treat as zero-event days.",
            ),
        ]
    )

    st.markdown("---")

    # Observation availability strip
    render_plotly_chart(
        _build_availability_strip(daily_df),
        key="reliability_availability_strip",
    )

    # Coordinate charts
    col_totals, col_src = st.columns((1.0, 1.2))
    with col_totals:
        render_plotly_chart(
            _build_coord_totals_chart(coord_src_df),
            key="reliability_coord_totals",
        )
    with col_src:
        render_plotly_chart(
            _build_missing_by_source_chart(coord_src_df, top_n=20),
            key="reliability_missing_by_source",
        )

    # Mandatory safeguards box
    limitations = metadata.get("limitations", [])
    if limitations:
        with st.container(border=True):
            st.markdown("**Mandatory Analytical Safeguards**")
            for item in limitations:
                st.markdown(f"- {item}")

    # Expandable audit tables
    tab_coord, tab_interval, tab_val, tab_src = st.tabs(
        [
            "Coordinate Anomaly Summary",
            "Interval Quality Summary",
            "Validation Checks",
            "Per-Source Breakdown",
        ]
    )
    with tab_coord:
        st.dataframe(coord_anom_df, width="stretch", hide_index=True)
    with tab_interval:
        st.dataframe(interval_qual_df, width="stretch", hide_index=True)
    with tab_val:
        st.dataframe(validation_df, width="stretch", hide_index=True)
    with tab_src:
        st.dataframe(
            coord_src_df.sort_values("MissingStartCoordinateCount", ascending=False),
            width="stretch",
            hide_index=True,
        )