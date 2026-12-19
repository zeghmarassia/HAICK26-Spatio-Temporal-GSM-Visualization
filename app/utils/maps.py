"""Shared map construction utilities for precomputed spatial aggregates."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from app.utils.charts import apply_plotly_theme


def build_cell_map(
    cells: pd.DataFrame,
    color_column: str = "EventCount",
    size_column: str = "EventCount",
) -> go.Figure:
    """Create a responsive centroid map from a projected cell aggregate."""
    required = {"LongitudeCenter", "LatitudeCenter", color_column, size_column}
    missing = required.difference(cells.columns)
    if missing:
        raise ValueError(
            f"Cell aggregate is missing columns: {', '.join(sorted(missing))}."
        )
    if cells.empty:
        raise ValueError("Cell aggregate contains no rows to map.")

    longitude = pd.to_numeric(cells["LongitudeCenter"], errors="coerce")
    latitude = pd.to_numeric(cells["LatitudeCenter"], errors="coerce")
    color_values = pd.to_numeric(cells[color_column], errors="coerce")
    size_values = pd.to_numeric(cells[size_column], errors="coerce")
    values = (longitude, latitude, color_values, size_values)
    if any(not np.isfinite(value.to_numpy(dtype=float)).all() for value in values):
        raise ValueError("Cell map coordinates and values must all be finite numbers.")
    if (size_values < 0).any():
        raise ValueError("Cell map marker sizes cannot be based on negative values.")

    maximum_size = float(size_values.max())
    if maximum_size > 0:
        marker_sizes = 7 + 15 * np.sqrt(size_values / maximum_size)
    else:
        marker_sizes = np.full(len(cells), 7.0)

    figure = go.Figure(
        go.Scattermap(
            lon=longitude,
            lat=latitude,
            mode="markers",
            marker={
                "size": marker_sizes,
                "color": color_values,
                "colorscale": "Cividis",
                "showscale": True,
                "colorbar": {"title": color_column},
                "opacity": 0.85,
            },
            customdata=np.column_stack((size_values, color_values)),
            hovertemplate=(
                "Longitude: %{lon:.2f}<br>"
                "Latitude: %{lat:.2f}<br>"
                f"{size_column}: %{{customdata[0]:,.0f}}<br>"
                f"{color_column}: %{{customdata[1]:,.2f}}"
                "<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        map={
            "style": "carto-darkmatter",
            "center": {
                "lon": float(longitude.mean()),
                "lat": float(latitude.mean()),
            },
            "zoom": 4,
        },
        height=620,
    )
    return apply_plotly_theme(figure)
