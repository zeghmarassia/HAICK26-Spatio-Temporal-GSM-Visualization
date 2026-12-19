"""Event explorer page."""

from app.components.layout import render_empty_state, render_page_header


def render() -> None:
    render_page_header(
        "Event Explorer",
        "Inspect individual report records. No device identifier is available, "
        "so device trajectories will not be inferred.",
    )
    render_empty_state(
        "Event exploration pending",
        "Filtered event-level search is not implemented yet.",
    )
