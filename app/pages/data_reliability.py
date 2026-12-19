"""Data reliability page."""

from app.components.layout import render_empty_state, render_page_header


def render() -> None:
    render_page_header(
        "Data Reliability",
        "Review source-report availability and timestamp or coordinate quality. "
        "Coordinate flags are candidates for investigation, not confirmed GPS failures.",
    )
    render_empty_state(
        "Reliability analysis pending",
        "Observation, interval, and coordinate-quality views are not implemented yet.",
    )
