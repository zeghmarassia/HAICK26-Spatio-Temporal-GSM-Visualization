"""Shared 0.1-degree grid definition used by spatial analyses."""

import numpy as np


GRID_SIZE = 0.1
EARTH_GRID_LON_MIN, EARTH_GRID_LON_MAX = -8.5, 38.3
EARTH_GRID_LAT_MIN, EARTH_GRID_LAT_MAX = -6.7, 38.4
LON_EDGES = np.arange(
    EARTH_GRID_LON_MIN, EARTH_GRID_LON_MAX + GRID_SIZE, GRID_SIZE
)
LAT_EDGES = np.arange(
    EARTH_GRID_LAT_MIN, EARTH_GRID_LAT_MAX + GRID_SIZE, GRID_SIZE
)
GRID_LATITUDE_COUNT = len(LAT_EDGES) - 1
GRID_CELL_COUNT = (len(LON_EDGES) - 1) * GRID_LATITUDE_COUNT


def assign_grid_indices(longitude, latitude):
    """Return in-grid masks and integer cell indices for longitude/latitude pairs."""
    longitude = np.asarray(longitude, dtype=np.float64)
    latitude = np.asarray(latitude, dtype=np.float64)
    if longitude.shape != latitude.shape:
        raise ValueError("Longitude and latitude arrays must have matching shapes.")

    inside = (
        np.isfinite(longitude)
        & np.isfinite(latitude)
        & (longitude >= LON_EDGES[0])
        & (longitude <= LON_EDGES[-1])
        & (latitude >= LAT_EDGES[0])
        & (latitude <= LAT_EDGES[-1])
    )
    longitude_index = np.full(longitude.shape, -1, dtype=np.int64)
    latitude_index = np.full(latitude.shape, -1, dtype=np.int64)
    if not inside.any():
        return inside, longitude_index, latitude_index

    longitude_index[inside] = (
        np.searchsorted(LON_EDGES, longitude[inside], side="right") - 1
    )
    latitude_index[inside] = (
        np.searchsorted(LAT_EDGES, latitude[inside], side="right") - 1
    )
    longitude_index[inside & (longitude == LON_EDGES[-1])] = len(LON_EDGES) - 2
    latitude_index[inside & (latitude == LAT_EDGES[-1])] = len(LAT_EDGES) - 2
    return inside, longitude_index, latitude_index


def grid_cell_ids(longitude_index, latitude_index):
    """Encode integer grid indices as collision-free row-major cell IDs."""
    longitude_index = np.asarray(longitude_index, dtype=np.int64)
    latitude_index = np.asarray(latitude_index, dtype=np.int64)
    return longitude_index * GRID_LATITUDE_COUNT + latitude_index


def grid_cell_centers(cell_ids):
    """Decode cell IDs into rounded longitude and latitude centers."""
    cell_ids = np.asarray(cell_ids, dtype=np.int64)
    longitude_index = cell_ids // GRID_LATITUDE_COUNT
    latitude_index = cell_ids % GRID_LATITUDE_COUNT
    longitude_center = (
        LON_EDGES[longitude_index] + GRID_SIZE / 2
    ).round(2)
    latitude_center = (
        LAT_EDGES[latitude_index] + GRID_SIZE / 2
    ).round(2)
    return longitude_center, latitude_center


def assign_grid_centers(longitude, latitude):
    """Return in-grid masks and rounded centers using the existing 0.1-degree grid."""
    inside, longitude_index, latitude_index = assign_grid_indices(
        longitude, latitude
    )
    longitude_center = np.full(len(inside), np.nan, dtype=np.float64)
    latitude_center = np.full(len(inside), np.nan, dtype=np.float64)
    if inside.any():
        longitude_center[inside] = (
            LON_EDGES[longitude_index[inside]]
            + GRID_SIZE / 2
        ).round(2)
        latitude_center[inside] = (
            LAT_EDGES[latitude_index[inside]]
            + GRID_SIZE / 2
        ).round(2)
    return inside, longitude_center, latitude_center
