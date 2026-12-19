"""Spatial intelligence page."""

from app.components.layout import render_empty_state, render_page_header


def render() -> None:
    render_page_header(
        "Spatial Intelligence",
        "Explore event endpoints and precomputed activity by the existing "
        "0.1-degree grid. Empty cells do not establish healthy coverage.",
    )
    render_empty_state(
        "Spatial analysis pending",
        "Spatial maps and cell-level comparisons are not implemented yet.",
    )
