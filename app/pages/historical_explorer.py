"""Historical explorer page."""

from app.components.layout import render_empty_state, render_page_header


def render() -> None:
    render_page_header(
        "Historical Explorer",
        "Review event starts and event-record activity over time. Summed "
        "recorded duration or interval overlap is not unique outage time.",
    )
    render_empty_state(
        "Historical analysis pending",
        "Temporal filters and historical visualizations are not implemented yet.",
    )
