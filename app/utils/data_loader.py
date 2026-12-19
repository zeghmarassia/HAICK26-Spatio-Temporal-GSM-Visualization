"""Cached, validated loaders for precomputed dashboard aggregates."""

import json
from pathlib import Path
from typing import Optional, Sequence

import pandas as pd
import pyarrow as pa
import streamlit as st

from app.utils.config import (
    AGGREGATE_FILES,
    AGGREGATE_REQUIRED_COLUMNS,
    METADATA_PATH,
    aggregate_path,
)


class DashboardDataError(RuntimeError):
    """Raised when a prepared dashboard dataset is missing or invalid."""


@st.cache_data(show_spinner=False, ttl=600)
def _read_frame(
    path: str,
    modified_ns: int,
    file_size: int,
    extension: str,
    columns: Optional[tuple[str, ...]],
) -> pd.DataFrame:
    del modified_ns, file_size
    if extension == ".csv":
        return pd.read_csv(path, usecols=list(columns) if columns else None)
    if extension == ".parquet":
        return pd.read_parquet(
            path,
            columns=list(columns) if columns else None,
            engine="pyarrow",
        )
    raise DashboardDataError(f"Unsupported aggregate format: {extension}")


@st.cache_data(show_spinner=False, ttl=600)
def _read_metadata(path: str, modified_ns: int, file_size: int) -> dict:
    del modified_ns, file_size
    with Path(path).open("r", encoding="utf-8") as metadata_file:
        metadata = json.load(metadata_file)
    if not isinstance(metadata, dict):
        raise DashboardDataError("Dashboard metadata must contain a JSON object.")
    return metadata


def get_missing_aggregate_files() -> tuple[str, ...]:
    """Return names of expected Phase 2 tables that are not present."""
    return tuple(
        name for name in AGGREGATE_FILES if not aggregate_path(name).is_file()
    )


def _validate_frame(
    name: str,
    frame: pd.DataFrame,
    requested_columns: Optional[tuple[str, ...]],
) -> None:
    required = set(AGGREGATE_REQUIRED_COLUMNS[name])
    expected = set(requested_columns) if requested_columns else required
    missing = expected.difference(frame.columns)
    if missing:
        raise DashboardDataError(
            f"{name} is missing required columns: {', '.join(sorted(missing))}."
        )
    if frame.empty:
        raise DashboardDataError(f"{name} contains no aggregate rows.")
    if name == "validation_summary.csv" and "Passed" in frame.columns:
        if not frame["Passed"].fillna(False).astype(bool).all():
            raise DashboardDataError(
                "Phase 2 validation_summary.csv contains failed checks."
            )


def load_aggregate(
    name: str,
    columns: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """Load one known aggregate, optionally projecting selected columns."""
    if name not in AGGREGATE_FILES:
        raise DashboardDataError(f"Unknown dashboard aggregate: {name}")

    requested_columns = tuple(columns) if columns is not None else None
    if requested_columns is not None:
        unknown = set(requested_columns).difference(
            AGGREGATE_REQUIRED_COLUMNS[name]
        )
        if unknown:
            raise DashboardDataError(
                f"Unsupported columns for {name}: {', '.join(sorted(unknown))}."
            )

    path = aggregate_path(name)
    if not path.is_file():
        raise DashboardDataError(
            f"Prepared dataset is missing: {path}. "
            "Run the Phase 2 data-preparation script to create it."
        )

    try:
        stat = path.stat()
        frame = _read_frame(
            str(path),
            stat.st_mtime_ns,
            stat.st_size,
            path.suffix.lower(),
            requested_columns,
        )
        _validate_frame(name, frame, requested_columns)
    except DashboardDataError:
        raise
    except (
        OSError,
        UnicodeError,
        ValueError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        pa.ArrowException,
    ) as exc:
        raise DashboardDataError(
            f"Could not read prepared dataset {path}: {exc}"
        ) from exc
    return frame


def load_metadata() -> dict:
    """Load the small Phase 2 metadata document with cache invalidation."""
    if not METADATA_PATH.is_file():
        raise DashboardDataError(
            f"Dashboard metadata is missing: {METADATA_PATH}."
        )
    try:
        stat = METADATA_PATH.stat()
        return _read_metadata(
            str(METADATA_PATH),
            stat.st_mtime_ns,
            stat.st_size,
        )
    except DashboardDataError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DashboardDataError(
            f"Could not read dashboard metadata {METADATA_PATH}: {exc}"
        ) from exc
