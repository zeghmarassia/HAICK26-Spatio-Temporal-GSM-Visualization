"""Dashboard page registry."""

from collections.abc import Callable

from app.pages import (
    data_reliability,
    event_explorer,
    executive_overview,
    historical_explorer,
    spatial_intelligence,
)

PageRenderer = Callable[[], None]

PAGES: dict[str, PageRenderer] = {
    "Executive Overview": executive_overview.render,
    "Spatial Intelligence": spatial_intelligence.render,
    "Historical Explorer": historical_explorer.render,
    "Data Reliability": data_reliability.render,
    "Event Explorer": event_explorer.render,
}
