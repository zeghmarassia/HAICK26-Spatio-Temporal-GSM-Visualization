"""Shared KPI metric-row component."""

from dataclasses import dataclass
from typing import Optional, Sequence, Union

import streamlit as st


MetricValue = Union[str, int, float]


@dataclass(frozen=True)
class KpiMetric:
    label: str
    value: MetricValue
    delta: Optional[str] = None
    help_text: Optional[str] = None


def render_metric_row(metrics: Sequence[KpiMetric]) -> None:
    """Render a responsive row of Streamlit metric cards."""
    if not metrics:
        return

    columns = st.columns(len(metrics))
    for column, metric in zip(columns, metrics):
        with column:
            st.metric(
                label=metric.label,
                value=metric.value,
                delta=metric.delta,
                help=metric.help_text,
                border=True,
            )
