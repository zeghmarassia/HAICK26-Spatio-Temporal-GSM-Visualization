"""Historical explorer page — Phase 6."""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.layout import render_empty_state, render_page_header
from app.components.metrics import KpiMetric, render_metric_row
from app.utils.charts import COLORBLIND_PALETTE, PRIMARY_ACCENT, render_plotly_chart
from app.utils.data_loader import load_aggregate

WEEKDAY_ORDER = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

METRIC_OPTIONS = {
    "Event Starts (EventStartCount)": ("EventStartCount", "events", ",.0f"),
    "Active Events (ActiveEventCount)": ("ActiveEventCount", "events", ",.0f"),
    "Interval Overlap (Hours)": ("IntervalOverlapHours", "hours", ",.1f"),
}


def _format_int(value: Any) -> str:
    return f"{int(value):,}"


def _prepare_daily(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["TimeBinStart"] = pd.to_datetime(out["TimeBinStart"])
    out["Date"] = out["TimeBinStart"].dt.date
    out["HasSourceReport"] = out["HasSourceReport"].fillna(False).astype(bool)
    out["IntervalOverlapHours"] = out["IntervalOverlapSeconds"].fillna(0) / 3600.0
    out["YearMonth"] = out["TimeBinStart"].dt.to_period("M").astype(str)
    out["WeekdayName"] = out["TimeBinStart"].dt.day_name()
    return out.sort_values("TimeBinStart")


def _prepare_hourly(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["TimeBinStart"] = pd.to_datetime(out["TimeBinStart"])
    out["EventDate"] = pd.to_datetime(out["EventDate"]).dt.date
    out["HasSourceReport"] = out["HasSourceReport"].fillna(False).astype(bool)
    out["IntervalOverlapHours"] = out["IntervalOverlapSeconds"].fillna(0) / 3600.0
    out["WeekdayName"] = out["TimeBinStart"].dt.day_name()
    return out.sort_values("TimeBinStart")


def _build_timeseries_chart(
    df: pd.DataFrame,
    metric_col: str,
    metric_label: str,
    unit: str,
    granularity: str,
) -> go.Figure:
    """Line chart with explicit gaps for unobserved bins."""
    plot_df = df.copy()
    plot_df["PlotValue"] = plot_df[metric_col].where(plot_df["HasSourceReport"], other=None)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=plot_df["TimeBinStart"],
            y=plot_df["PlotValue"],
            mode="lines",
            name=metric_label,
            line={"color": PRIMARY_ACCENT, "width": 1.8 if granularity == "Daily" else 1.2},
            connectgaps=False,
            hovertemplate=(
                "<b>%{x|%Y-%m-%d %H:%M}</b><br>"
                f"{metric_label}: %{{y:,.1f}} {unit}<extra></extra>"
            ),
        )
    )

    if granularity == "Daily":
        gap_mask = ~plot_df["HasSourceReport"]
        if gap_mask.any():
            starts = plot_df.loc[gap_mask & ~gap_mask.shift(1, fill_value=False), "TimeBinStart"]
            ends = plot_df.loc[gap_mask & ~gap_mask.shift(-1, fill_value=False), "TimeBinStart"]
            for start, end in zip(starts, ends):
                if (end - start).days + 1 >= 7:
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
        title=f"{granularity} {metric_label} (Gaps = Unobserved)",
        xaxis_title="Time",
        yaxis_title=f"{metric_label} ({unit})",
        height=370,
        showlegend=False,
    )
    return fig


def _build_monthly_chart(daily_df: pd.DataFrame, metric_col: str, unit: str) -> go.Figure:
    observed = daily_df.loc[daily_df["HasSourceReport"]].copy()
    all_months = sorted(daily_df["YearMonth"].unique())
    agg = (
        observed.groupby("YearMonth")[metric_col]
        .agg(["sum", "mean", "count"])
        .reindex(all_months)
        .reset_index()
    )
    agg["mean"] = agg["mean"].fillna(0)
    agg["count"] = agg["count"].fillna(0).astype(int)

    colors = [
        "rgba(153, 153, 153, 0.35)" if c == 0 else PRIMARY_ACCENT
        for c in agg["count"]
    ]
    fig = go.Figure(
        data=[
            go.Bar(
                x=agg["YearMonth"],
                y=agg["mean"],
                marker_color=colors,
                customdata=agg[["count"]],
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    f"Mean / observed day: %{{y:,.1f}} {unit}<br>"
                    "Observed days: %{customdata[0]}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title="Monthly Seasonality (Mean per Observed Day)",
        xaxis_title="Month (gray = 0 observed days)",
        yaxis_title=f"Mean per observed day ({unit})",
        height=340,
        showlegend=False,
    )
    return fig


def _build_weekday_chart(daily_df: pd.DataFrame, metric_col: str, unit: str) -> go.Figure:
    observed = daily_df.loc[daily_df["HasSourceReport"]].copy()
    agg = (
        observed.groupby("WeekdayName")[metric_col]
        .agg(["mean", "count"])
        .reindex(WEEKDAY_ORDER)
        .reset_index()
    )
    bar_colors = [
        COLORBLIND_PALETTE[1] if d in ("Friday", "Saturday") else COLORBLIND_PALETTE[2]
        for d in agg["WeekdayName"]
    ]
    fig = go.Figure(
        data=[
            go.Bar(
                x=agg["WeekdayName"],
                y=agg["mean"].fillna(0),
                marker_color=bar_colors,
                customdata=agg[["count"]].fillna(0),
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    f"Mean / observed day: %{{y:,.1f}} {unit}<br>"
                    "Observed days: %{customdata[0]:.0f}<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title="Weekday Pattern (Mean per Observed Day)",
        xaxis_title="Day of week (amber = Fri/Sat)",
        yaxis_title=f"Mean per observed day ({unit})",
        height=340,
        showlegend=False,
    )
    return fig


def _build_heatmap(hourly_df: pd.DataFrame, metric_col: str, unit: str) -> go.Figure:
    observed = hourly_df.loc[hourly_df["HasSourceReport"]].copy()
    if observed.empty:
        return go.Figure()

    pivot = (
        observed.groupby(["WeekdayName", "Hour"])[metric_col]
        .mean()
        .unstack(fill_value=0)
        .reindex(index=WEEKDAY_ORDER, columns=range(24), fill_value=0)
    )
    fig = go.Figure(
        data=go.Heatmap(
            z=pivot.to_numpy(),
            x=list(range(24)),
            y=list(WEEKDAY_ORDER),
            colorscale="Cividis",
            colorbar={"title": f"Mean {unit}"},
            hovertemplate=(
                "<b>%{y}, %{x:02d}:00</b><br>"
                f"Mean / observed hour: %{{z:,.1f}} {unit}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title="Weekday × Hour Activity Heatmap (Mean per Observed Hour)",
        xaxis_title="Hour of day (source local time)",
        yaxis_title="Weekday",
        xaxis={"dtick": 2},
        yaxis={"autorange": "reversed"},
        height=360,
    )
    return fig


def render() -> None:
    render_page_header(
        "Historical Explorer",
        "Explore temporal trends, seasonality, and weekday/hour patterns across "
        "March 2023 – March 2024. Unobserved dates are shown as gaps, never zeros.",
    )

    daily_raw = load_aggregate(
        "temporal_daily.parquet",
        columns=(
            "TimeBinStart",
            "EventStartCount",
            "ActiveEventCount",
            "IntervalOverlapSeconds",
            "SourceReportCountOnDate",
            "HasSourceReport",
        ),
    )
    hourly_raw = load_aggregate(
        "temporal_hourly.parquet",
        columns=(
            "TimeBinStart",
            "EventDate",
            "Hour",
            "EventStartCount",
            "ActiveEventCount",
            "IntervalOverlapSeconds",
            "SourceReportCountOnDate",
            "HasSourceReport",
        ),
    )

    daily_df = _prepare_daily(daily_raw)
    hourly_df = _prepare_hourly(hourly_raw)

    min_date = daily_df["Date"].min()
    max_date = daily_df["Date"].max()

    # Controls
    with st.container(border=True):
        c1, c2, c3 = st.columns((1.2, 1.3, 0.8))
        with c1:
            date_range = st.date_input(
                "Date range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
            )
        with c2:
            metric_label = st.selectbox(
                "Temporal metric",
                options=tuple(METRIC_OPTIONS),
                help=(
                    "Event starts count records starting in each bin; Active events count "
                    "valid positive intervals overlapping the bin; Interval overlap sums "
                    "the exact overlap duration within each bin."
                ),
            )
        with c3:
            granularity = st.radio(
                "Time-series resolution",
                options=("Daily", "Hourly"),
                horizontal=True,
            )

    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = date_range
    else:
        start_date = end_date = date_range if not isinstance(date_range, (tuple, list)) else date_range[0]

    daily_filt = daily_df.loc[(daily_df["Date"] >= start_date) & (daily_df["Date"] <= end_date)].copy()
    hourly_filt = hourly_df.loc[(hourly_df["EventDate"] >= start_date) & (hourly_df["EventDate"] <= end_date)].copy()

    if daily_filt.empty:
        render_empty_state("No dates in range", "Adjust the date range to view historical activity.")
        return

    metric_col, unit, fmt = METRIC_OPTIONS[metric_label]
    observed_daily = daily_filt.loc[daily_filt["HasSourceReport"]]
    observed_days = int(len(observed_daily))
    unobserved_days = int(len(daily_filt) - observed_days)

    total_val = float(observed_daily[metric_col].sum()) if observed_days > 0 else 0.0
    mean_val = float(observed_daily[metric_col].mean()) if observed_days > 0 else 0.0
    if observed_days > 0:
        peak_row = observed_daily.loc[observed_daily[metric_col].idxmax()]
        peak_date_str = peak_row["TimeBinStart"].strftime("%Y-%m-%d")
        peak_val_str = f"{peak_row[metric_col]:{fmt}}"
    else:
        peak_date_str, peak_val_str = "—", "N/A"

    # KPI Row
    render_metric_row(
        [
            KpiMetric(
                label="Observed Dates",
                value=_format_int(observed_days),
                delta=f"{unobserved_days} unobserved",
                help_text="Calendar days with at least one source report vs. days with no source reports in the selected window.",
            ),
            KpiMetric(
                label=f"Total ({unit})",
                value=f"{total_val:{fmt}}",
                help_text="Sum across observed dates in the selected window. Interval overlap sums are not unique outage time.",
            ),
            KpiMetric(
                label="Mean / Observed Day",
                value=f"{mean_val:{fmt}}",
                help_text="Computed strictly over observed dates so missing windows do not pull the average downward.",
            ),
            KpiMetric(
                label="Peak Observed Day",
                value=peak_val_str,
                delta=peak_date_str,
                help_text="Highest single-day value for the selected metric within the date range.",
            ),
        ]
    )

    st.markdown("---")

    # Coordinated main time series
    ts_df = daily_filt if granularity == "Daily" else hourly_filt
    if granularity == "Hourly" and len(daily_filt) > 45:
        st.info("Tip: Narrow the date range (≤ 45 days) for sharper hourly detail.")
    render_plotly_chart(
        _build_timeseries_chart(ts_df, metric_col, metric_label, unit, granularity),
        key="historical_timeseries",
    )

    # Monthly & Weekday
    col_month, col_wk = st.columns((1.1, 1.0))
    with col_month:
        render_plotly_chart(
            _build_monthly_chart(daily_filt, metric_col, unit),
            key="historical_monthly",
        )
    with col_wk:
        render_plotly_chart(
            _build_weekday_chart(daily_filt, metric_col, unit),
            key="historical_weekday",
        )

    # Weekday x Hour Heatmap
    render_plotly_chart(
        _build_heatmap(hourly_filt, metric_col, unit),
        key="historical_heatmap",
    )

    # Safeguards
    with st.container(border=True):
        st.markdown("**Temporal Interpretation Safeguards**")
        st.markdown(
            "- **Gaps are not zeros:** October and November 2023 contain no source reports and are excluded from averages.\n"
            "- **Interval overlap:** Duration-based views use `max(0, min(end, bin_end) - max(start, bin_start))` for valid positive intervals; negative/zero/missing intervals are excluded.\n"
            "- **Friday & Saturday dip:** Recorded event counts are lower on Friday and Saturday; the underlying cause is unknown from this dataset."
        )

    with st.expander("View Filtered Daily Table", expanded=False):
        st.dataframe(
            daily_filt[
                [
                    "TimeBinStart",
                    "HasSourceReport",
                    "SourceReportCountOnDate",
                    "EventStartCount",
                    "ActiveEventCount",
                    "IntervalOverlapHours",
                ]
            ],
            width="stretch",
            hide_index=True,
        )