"""Executive overview page."""

from app.components.layout import render_empty_state, render_page_header


def render() -> None:
    render_page_header(
        "Executive Overview",
        "A record-based summary of observed GSM low-signal reports; event "
        "absence is not a measure of healthy coverage.",
    )
    render_empty_state(
        "Overview pending",
        "The executive summary will be implemented in a later dashboard phase.",
    )
