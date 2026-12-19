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
    for index, (column, metric) in enumerate(zip(columns, metrics)):
        card_key = f"kpi-card-{index}"
        with column:
            st.html(
                f"""
                <style>
                .st-key-{card_key} {{
                    transition:
                        transform 220ms ease,
                        box-shadow 220ms ease,
                        border-color 220ms ease,
                        background-color 220ms ease;
                    border-radius: 0.75rem;
                }}
                .st-key-{card_key}:hover {{
                    transform: translateY(-5px);
                    box-shadow: 0 14px 28px rgba(15, 23, 42, 0.18);
                    border-color: #5B8DEF;
                }}
                @media (prefers-reduced-motion: reduce) {{
                    .st-key-{card_key} {{
                        transition: none;
                    }}
                    .st-key-{card_key}:hover {{
                        transform: none;
                    }}
                }}
                </style>
                """
            )
            with st.container(key=card_key, border=True):
                st.metric(
                    label=metric.label,
                    value=metric.value,
                    delta=metric.delta,
                    help=metric.help_text,
                    border=False,
                )
