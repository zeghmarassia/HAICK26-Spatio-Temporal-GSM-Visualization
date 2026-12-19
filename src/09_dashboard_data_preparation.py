"""Build bounded, reproducible aggregates for the HAICK dashboard."""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

try:
    from spatial_grid import (
        GRID_CELL_COUNT,
        GRID_SIZE,
        LON_EDGES,
        LAT_EDGES,
        assign_grid_indices,
        grid_cell_centers,
        grid_cell_ids,
    )
except ModuleNotFoundError as error:
    if error.name != "spatial_grid":
        raise
    from src.spatial_grid import (
        GRID_CELL_COUNT,
        GRID_SIZE,
        LON_EDGES,
        LAT_EDGES,
        assign_grid_indices,
        grid_cell_centers,
        grid_cell_ids,
    )


PROJECT_DIR = Path(__file__).resolve().parents[1]
ENGINEERED_DIR = PROJECT_DIR / "data" / "processed" / "engineered_parquet"
OUTPUT_DIR = PROJECT_DIR / "data" / "processed" / "dashboard_aggregates"
STAGING_DIR = OUTPUT_DIR.with_name(OUTPUT_DIR.name + ".tmp")
TABLE_DIR = PROJECT_DIR / "docs" / "tables"
BATCH_SIZE = 100_000
EXPECTED_FILE_COUNT = 334
EXPECTED_TOTAL_ROWS = 16_113_835
EXPECTED_START_ENDPOINTS = 12_710_547
EXPECTED_END_ENDPOINTS = 16_096_862
EXPECTED_NUMERIC_EVENT_VALUES = 16_113_728
EXPECTED_OBSERVED_DATES = 334
SCRIPT_VERSION = "1.1"
DAY_SECONDS = 86_400
HOUR_SECONDS = 3_600
SECOND_NS = 1_000_000_000
NAT_NS = np.iinfo(np.int64).min

REQUIRED_COLUMNS = (
    "EventValue",
    "EventStartTimestamp",
    "EventEndTimestamp",
    "start_timestamp_valid",
    "end_timestamp_valid",
    "negative_interval",
    "DurationSeconds",
    "duration_malformed",
    "StartLongLat",
    "EndLongLat",
    "StartLongitude",
    "StartLatitude",
    "EndLongitude",
    "EndLatitude",
    "start_coordinate_valid",
    "end_coordinate_valid",
    "start_coordinate_malformed",
    "end_coordinate_malformed",
    "start_coordinate_out_of_range",
    "end_coordinate_out_of_range",
    "source_file",
)

OUTPUT_FILES = (
    "spatial_cell_summary.csv",
    "spatial_cell_daily.parquet",
    "temporal_daily.parquet",
    "temporal_hourly.parquet",
    "event_value_distribution.csv",
    "event_value_daily.parquet",
    "coordinate_anomaly_summary.csv",
    "coordinate_anomaly_by_source.csv",
    "interval_quality_summary.csv",
    "validation_summary.csv",
    "dashboard_aggregate_metadata.json",
)


def interval_overlap_seconds(event_start, event_end, window_start, window_end):
    """Return overlap seconds using half-open event and reporting intervals."""
    values = (event_start, event_end, window_start, window_end)
    if any(pd.isna(value) for value in values):
        return None
    if event_end < event_start:
        raise ValueError("An event interval cannot end before it starts.")
    if window_end <= window_start:
        raise ValueError("A reporting window must have positive duration.")
    overlap_start = max(event_start, window_start)
    overlap_end = min(event_end, window_end)
    return max(0.0, (overlap_end - overlap_start).total_seconds())


def accumulate_interval_bins(
    start_seconds,
    end_seconds,
    valid_interval,
    bin_seconds,
    first_bin,
    active_difference,
    full_duration_difference,
    edge_duration,
):
    """Accumulate interval overlaps with range differences, without row expansion."""
    if bin_seconds <= 0:
        raise ValueError("Bin duration must be positive.")
    if not (
        len(start_seconds)
        == len(end_seconds)
        == len(valid_interval)
    ):
        raise ValueError("Interval arrays must have matching lengths.")

    start_seconds = np.asarray(start_seconds, dtype=np.int64)
    end_seconds = np.asarray(end_seconds, dtype=np.int64)
    valid_interval = np.asarray(valid_interval, dtype=bool)
    if (valid_interval & (end_seconds <= start_seconds)).any():
        raise ValueError("Only positive, ordered intervals can be accumulated.")

    selected_starts = start_seconds[valid_interval]
    selected_ends = end_seconds[valid_interval]
    if not len(selected_starts):
        return 0

    first_indices = selected_starts // bin_seconds - first_bin
    last_indices = (selected_ends - 1) // bin_seconds - first_bin
    bin_count = len(edge_duration)
    if (
        (first_indices < 0).any()
        or (last_indices >= bin_count).any()
        or (last_indices < first_indices).any()
    ):
        raise ValueError("An interval falls outside the precomputed time-bin range.")

    np.add.at(active_difference, first_indices, 1)
    np.add.at(active_difference, last_indices + 1, -1)

    same_bin = first_indices == last_indices
    if same_bin.any():
        np.add.at(
            edge_duration,
            first_indices[same_bin],
            selected_ends[same_bin] - selected_starts[same_bin],
        )

    crosses_bins = ~same_bin
    if crosses_bins.any():
        crossing_starts = selected_starts[crosses_bins]
        crossing_ends = selected_ends[crosses_bins]
        crossing_first = first_indices[crosses_bins]
        crossing_last = last_indices[crosses_bins]
        np.add.at(
            edge_duration,
            crossing_first,
            (crossing_first + first_bin + 1) * bin_seconds - crossing_starts,
        )
        np.add.at(
            edge_duration,
            crossing_last,
            crossing_ends - (crossing_last + first_bin) * bin_seconds,
        )

        has_full_bins = crossing_last > crossing_first + 1
        if has_full_bins.any():
            full_first = crossing_first[has_full_bins] + 1
            full_last = crossing_last[has_full_bins]
            np.add.at(full_duration_difference, full_first, bin_seconds)
            np.add.at(full_duration_difference, full_last, -bin_seconds)

    return int(np.sum(selected_ends - selected_starts, dtype=np.int64))


def finalize_interval_bins(active_difference, full_duration_difference, edge_duration):
    """Return per-bin active-record counts and exact overlap seconds."""
    active = np.cumsum(active_difference[:-1], dtype=np.int64)
    full_seconds = np.cumsum(full_duration_difference[:-1], dtype=np.int64)
    overlap = full_seconds + edge_duration
    if (active < 0).any() or (overlap < 0).any():
        raise ValueError("Interval-bin accumulation produced negative values.")
    return active, overlap


def _as_bool(frame, column):
    if column not in frame:
        raise ValueError(f"Required Parquet field is missing: {column}")
    return frame[column].fillna(False).to_numpy(dtype=bool)


def _timestamp_ns(frame, column):
    values = pd.to_datetime(frame[column], errors="coerce")
    return values.to_numpy(dtype="datetime64[ns]").view(np.int64)


def _timestamp_bounds(files):
    minimum_start = None
    maximum_start = None
    maximum_end = None
    total_rows = 0
    input_records = []

    for path in files:
        parquet = pq.ParquetFile(path)
        names = set(parquet.schema_arrow.names)
        missing = set(REQUIRED_COLUMNS).difference(names)
        if missing:
            raise ValueError(
                f"{path.name} is missing required columns: "
                + ", ".join(sorted(missing))
            )
        if parquet.metadata.num_row_groups != 1:
            raise ValueError(
                f"Expected one row group in {path.name}; "
                f"found {parquet.metadata.num_row_groups}."
            )
        total_rows += parquet.metadata.num_rows
        input_records.append(
            {
                "file": path.name,
                "rows": parquet.metadata.num_rows,
                "size_bytes": path.stat().st_size,
                "modified_time_ns": path.stat().st_mtime_ns,
            }
        )

        row_group = parquet.metadata.row_group(0)
        for field in ("EventStartTimestamp", "EventEndTimestamp"):
            index = parquet.schema_arrow.get_field_index(field)
            statistics = row_group.column(index).statistics
            if statistics is None or statistics.min is None or statistics.max is None:
                continue
            lower = pd.Timestamp(statistics.min).value // SECOND_NS
            upper = pd.Timestamp(statistics.max).value // SECOND_NS
            if field == "EventStartTimestamp":
                minimum_start = lower if minimum_start is None else min(minimum_start, lower)
                maximum_start = upper if maximum_start is None else max(maximum_start, upper)
            else:
                maximum_end = upper if maximum_end is None else max(maximum_end, upper)

    if minimum_start is None or maximum_start is None or maximum_end is None:
        raise ValueError("Timestamp statistics are incomplete in the input Parquet.")
    if total_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_ROWS:,} input rows; found {total_rows:,}."
        )
    return total_rows, minimum_start, maximum_start, maximum_end, input_records


def _check_manifest(files):
    manifest_path = ENGINEERED_DIR / "feature_engineering_manifest.csv"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Feature manifest not found: {manifest_path}")
    manifest = pd.read_csv(manifest_path)
    expected_names = {path.name for path in files}
    if (
        len(manifest) != len(files)
        or set(manifest["source_file"]) != expected_names
        or not manifest["status"].eq("success").all()
    ):
        raise ValueError("Engineered Parquet files do not reconcile to the manifest.")
    rows_by_file = manifest.set_index("source_file")["rows_processed"].to_dict()
    for path in files:
        if int(rows_by_file[path.name]) != pq.ParquetFile(path).metadata.num_rows:
            raise ValueError(f"Manifest row count differs for {path.name}.")


def _new_temporal_counters(size):
    names = (
        "EventStartCount",
        "StartEndpointCount",
        "EndEndpointCount",
        "ReportedDurationCountAtStart",
        "ReportedDurationSumAtStartSeconds",
        "MissingEndTimestampStartingCount",
        "NegativeIntervalStartingCount",
        "ZeroLengthIntervalStartingCount",
        "ValidPositiveIntervalStartingCount",
    )
    return {name: np.zeros(size, dtype=np.int64) for name in names}


def _increment_counts(target, indexes, selected):
    if selected.any():
        np.add.at(target, indexes[selected], 1)


def _validate_coordinate_flags(
    longitude,
    latitude,
    valid,
    endpoint,
):
    finite = np.isfinite(longitude) & np.isfinite(latitude)
    in_geographic_range = (
        (longitude >= -180)
        & (longitude <= 180)
        & (latitude >= -90)
        & (latitude <= 90)
    )
    if (valid & (~finite | ~in_geographic_range)).any():
        raise ValueError(f"{endpoint} valid-coordinate flag conflicts with values.")
    if ((~valid) & finite).any():
        raise ValueError(f"{endpoint} invalid-coordinate flag conflicts with values.")


def _source_coordinate_missing(frame, column):
    if column not in frame:
        raise ValueError(f"Required source coordinate field is missing: {column}")
    values = frame[column].astype("string")
    return (values.isna() | values.str.strip().eq("").fillna(False)).to_numpy(
        dtype=bool
    )


def _cell_indices(longitude, latitude, valid):
    inside, longitude_index, latitude_index = assign_grid_indices(
        longitude, latitude
    )
    selected = valid & inside
    cell_ids = np.full(len(longitude), -1, dtype=np.int64)
    if selected.any():
        cell_ids[selected] = grid_cell_ids(
            longitude_index[selected],
            latitude_index[selected],
        )
    return selected, cell_ids, inside


def _add_cell_daily_counts(daily_cells, encoded_keys, metric_index):
    if not len(encoded_keys):
        return
    unique_keys, counts = np.unique(encoded_keys, return_counts=True)
    for key, count in zip(unique_keys, counts):
        record = daily_cells.setdefault(int(key), [0, 0, 0, 0])
        record[metric_index] += int(count)


def _add_cell_daily_durations(daily_cells, encoded_keys, durations):
    if not len(encoded_keys):
        return
    unique_keys, inverse = np.unique(encoded_keys, return_inverse=True)
    counts = np.bincount(inverse, minlength=len(unique_keys))
    sums = np.zeros(len(unique_keys), dtype=np.int64)
    np.add.at(sums, inverse, durations)
    for key, count, duration_sum in zip(unique_keys, counts, sums):
        record = daily_cells.setdefault(int(key), [0, 0, 0, 0])
        record[2] += int(count)
        record[3] += int(duration_sum)


def _append_duration_chunks(duration_chunks, cell_ids, durations):
    if not len(cell_ids):
        return
    order = np.argsort(cell_ids, kind="stable")
    sorted_ids = cell_ids[order]
    sorted_durations = durations[order]
    split_points = np.flatnonzero(np.diff(sorted_ids)) + 1
    id_groups = np.split(sorted_ids, split_points)
    duration_groups = np.split(sorted_durations, split_points)
    for ids, values in zip(id_groups, duration_groups):
        duration_chunks.setdefault(int(ids[0]), []).append(values.copy())


def _source_id_by_path(source_file, expected_source_file, source_ids, source_id):
    if source_file.isna().any():
        raise ValueError(f"Missing source-file value in {expected_source_file}.")
    values = pd.unique(source_file.dropna().astype(str))
    if len(values) != 1:
        raise ValueError(
            "Each engineered Parquet file must contain one source report; "
            f"found {len(values)} in {expected_source_file}."
        )
    name = str(values[0])
    if source_id in source_ids and source_ids[source_id] != name:
        raise ValueError(f"Source report changed while scanning {expected_source_file}.")
    source_ids[source_id] = name
    return name


def _duration_validity(duration, duration_malformed):
    valid = np.isfinite(duration) & (duration >= 0) & ~duration_malformed
    if (valid & (duration != np.floor(duration))).any():
        raise ValueError("Recorded durations must be whole seconds.")
    return valid


def _scan_inputs(files, timestamp_bounds):
    total_rows, minimum_start, maximum_start, maximum_end, _ = timestamp_bounds
    first_day = minimum_start // DAY_SECONDS
    last_day = max(maximum_start, maximum_end) // DAY_SECONDS
    day_count = last_day - first_day + 1
    first_hour = first_day * 24
    last_hour = (last_day + 1) * 24 - 1
    hour_count = last_hour - first_hour + 1

    daily = _new_temporal_counters(day_count)
    hourly = _new_temporal_counters(hour_count)
    daily_active_difference = np.zeros(day_count + 1, dtype=np.int64)
    daily_overlap_difference = np.zeros(day_count + 1, dtype=np.int64)
    daily_overlap_edges = np.zeros(day_count, dtype=np.int64)
    hourly_active_difference = np.zeros(hour_count + 1, dtype=np.int64)
    hourly_overlap_difference = np.zeros(hour_count + 1, dtype=np.int64)
    hourly_overlap_edges = np.zeros(hour_count, dtype=np.int64)

    start_cell_count = np.zeros(GRID_CELL_COUNT, dtype=np.int64)
    end_cell_count = np.zeros(GRID_CELL_COUNT, dtype=np.int64)
    duration_cell_count = np.zeros(GRID_CELL_COUNT, dtype=np.int64)
    duration_cell_sum = np.zeros(GRID_CELL_COUNT, dtype=np.int64)
    duration_chunks = {}
    daily_cells = {}
    source_ids = {}
    source_days = {}
    source_record_counts = {}
    coordinate_source_counts = np.zeros((len(files), 11), dtype=np.int64)
    quality_counts = {
        "total_records": 0,
        "valid_start_timestamps": 0,
        "missing_start_timestamps": 0,
        "valid_end_timestamps": 0,
        "missing_end_timestamps": 0,
        "missing_end_with_valid_start": 0,
        "missing_start_with_valid_end": 0,
        "missing_both_timestamps": 0,
        "negative_intervals": 0,
        "zero_length_intervals": 0,
        "valid_positive_intervals": 0,
        "valid_recorded_durations": 0,
        "missing_recorded_durations": 0,
        "malformed_recorded_durations": 0,
        "negative_recorded_durations": 0,
        "valid_duration_without_start_date": 0,
        "spatial_start_without_start_date": 0,
        "spatial_end_without_start_date": 0,
        "spatial_duration_sum_without_start_date": 0,
        "valid_interval_overlap_seconds": 0,
        "numeric_event_values": 0,
        "missing_or_nonnumeric_event_values": 0,
        "event_values_outside_expected_range": 0,
        "event_values_without_start_date": 0,
    }
    event_value_counts = Counter()
    event_value_daily_counts = Counter()

    for file_number, path in enumerate(files, start=1):
        parquet = pq.ParquetFile(path)
        file_rows = 0
        source_name = None
        source_days[file_number - 1] = set()
        source_record_counts[file_number - 1] = 0

        for batch in parquet.iter_batches(
            batch_size=BATCH_SIZE,
            columns=list(REQUIRED_COLUMNS),
        ):
            frame = batch.to_pandas()
            row_count = len(frame)
            file_rows += row_count
            source_record_counts[file_number - 1] += row_count
            quality_counts["total_records"] += row_count

            current_source = _source_id_by_path(
                frame["source_file"], path.name, source_ids, file_number - 1
            )
            if source_name is None:
                source_name = current_source
            elif source_name != current_source:
                raise ValueError(f"Source report changed in {path.name}.")

            start_ns = _timestamp_ns(frame, "EventStartTimestamp")
            end_ns = _timestamp_ns(frame, "EventEndTimestamp")
            start_valid = _as_bool(frame, "start_timestamp_valid")
            end_valid = _as_bool(frame, "end_timestamp_valid")
            start_present = start_ns != NAT_NS
            end_present = end_ns != NAT_NS
            if not np.array_equal(start_valid, start_present):
                raise ValueError(f"Start timestamp validity flags disagree in {path.name}.")
            if not np.array_equal(end_valid, end_present):
                raise ValueError(f"End timestamp validity flags disagree in {path.name}.")

            negative_interval = _as_bool(frame, "negative_interval")
            calculated_negative = (
                start_valid & end_valid & (end_ns < start_ns)
            )
            if not np.array_equal(negative_interval, calculated_negative):
                raise ValueError(f"Negative interval flags disagree in {path.name}.")
            positive_interval = start_valid & end_valid & (end_ns > start_ns)
            zero_interval = start_valid & end_valid & (end_ns == start_ns)

            duration_series = pd.to_numeric(frame["DurationSeconds"], errors="coerce")
            duration = duration_series.to_numpy(
                dtype=np.float64, na_value=np.nan
            )
            duration_malformed = _as_bool(frame, "duration_malformed")
            duration_valid = _duration_validity(duration, duration_malformed)
            duration_values = np.zeros(row_count, dtype=np.int64)
            duration_values[duration_valid] = duration[duration_valid].astype(np.int64)

            event_value_series = pd.to_numeric(frame["EventValue"], errors="coerce")
            event_values = event_value_series.to_numpy(
                dtype=np.float64, na_value=np.nan
            )
            valid_event_value = np.isfinite(event_values)
            quality_counts["numeric_event_values"] += int(valid_event_value.sum())
            quality_counts["missing_or_nonnumeric_event_values"] += int(
                (~valid_event_value).sum()
            )
            quality_counts["event_values_outside_expected_range"] += int(
                (valid_event_value & ((event_values < 0) | (event_values > 29))).sum()
            )
            for value, count in pd.Series(
                event_values[valid_event_value]
            ).value_counts(sort=False).items():
                event_value_counts[float(value)] += int(count)
            event_value_counts[None] += int((~valid_event_value).sum())

            start_coordinate_valid = _as_bool(frame, "start_coordinate_valid")
            end_coordinate_valid = _as_bool(frame, "end_coordinate_valid")
            missing_start_coordinate = _source_coordinate_missing(
                frame, "StartLongLat"
            )
            missing_end_coordinate = _source_coordinate_missing(frame, "EndLongLat")
            if (
                (missing_start_coordinate & start_coordinate_valid).any()
                or (missing_end_coordinate & end_coordinate_valid).any()
            ):
                raise ValueError(f"Coordinate strings conflict with flags in {path.name}.")
            start_longitude = pd.to_numeric(
                frame["StartLongitude"], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            start_latitude = pd.to_numeric(
                frame["StartLatitude"], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            end_longitude = pd.to_numeric(
                frame["EndLongitude"], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            end_latitude = pd.to_numeric(
                frame["EndLatitude"], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            _validate_coordinate_flags(
                start_longitude, start_latitude, start_coordinate_valid, "Start"
            )
            _validate_coordinate_flags(
                end_longitude, end_latitude, end_coordinate_valid, "End"
            )

            start_inside, start_cells, start_in_grid = _cell_indices(
                start_longitude, start_latitude, start_coordinate_valid
            )
            end_inside, end_cells, end_in_grid = _cell_indices(
                end_longitude, end_latitude, end_coordinate_valid
            )
            start_outside_grid = start_coordinate_valid & ~start_in_grid
            end_outside_grid = end_coordinate_valid & ~end_in_grid

            quality_counts["valid_start_timestamps"] += int(start_valid.sum())
            quality_counts["missing_start_timestamps"] += int((~start_valid).sum())
            quality_counts["valid_end_timestamps"] += int(end_valid.sum())
            quality_counts["missing_end_timestamps"] += int((~end_valid).sum())
            quality_counts["missing_end_with_valid_start"] += int(
                (start_valid & ~end_valid).sum()
            )
            quality_counts["missing_start_with_valid_end"] += int(
                (~start_valid & end_valid).sum()
            )
            quality_counts["missing_both_timestamps"] += int(
                (~start_valid & ~end_valid).sum()
            )
            quality_counts["negative_intervals"] += int(negative_interval.sum())
            quality_counts["zero_length_intervals"] += int(zero_interval.sum())
            quality_counts["valid_positive_intervals"] += int(
                positive_interval.sum()
            )
            quality_counts["valid_recorded_durations"] += int(duration_valid.sum())
            quality_counts["missing_recorded_durations"] += int(
                (~np.isfinite(duration)).sum()
            )
            quality_counts["malformed_recorded_durations"] += int(
                duration_malformed.sum()
            )
            quality_counts["negative_recorded_durations"] += int(
                (np.isfinite(duration) & (duration < 0)).sum()
            )

            start_seconds = np.zeros(row_count, dtype=np.int64)
            end_seconds = np.zeros(row_count, dtype=np.int64)
            start_seconds[start_valid] = start_ns[start_valid] // SECOND_NS
            end_seconds[end_valid] = end_ns[end_valid] // SECOND_NS
            day_indexes = start_seconds // DAY_SECONDS - first_day
            hour_indexes = start_seconds // HOUR_SECONDS - first_hour
            if (
                (start_valid & ((day_indexes < 0) | (day_indexes >= day_count))).any()
                or (
                    start_valid
                    & ((hour_indexes < 0) | (hour_indexes >= hour_count))
                ).any()
            ):
                raise ValueError(f"Start timestamp is outside metadata bounds in {path.name}.")

            value_missing_start_date = ~start_valid & valid_event_value
            quality_counts["event_values_without_start_date"] += int(
                value_missing_start_date.sum()
            )
            if start_valid.any():
                value_frame = pd.DataFrame(
                    {
                        "DateIndex": day_indexes[start_valid],
                        "EventValue": event_values[start_valid],
                    }
                )
                for (day_index, value), count in value_frame.groupby(
                    ["DateIndex", "EventValue"], dropna=False, sort=False
                ).size().items():
                    event_value_daily_counts[
                        (
                            int(day_index),
                            None if pd.isna(value) else float(value),
                        )
                    ] += int(count)

            _increment_counts(daily["EventStartCount"], day_indexes, start_valid)
            _increment_counts(hourly["EventStartCount"], hour_indexes, start_valid)
            for counters, indexes in ((daily, day_indexes), (hourly, hour_indexes)):
                _increment_counts(
                    counters["StartEndpointCount"], indexes, start_valid & start_coordinate_valid
                )
                _increment_counts(
                    counters["EndEndpointCount"], indexes, start_valid & end_coordinate_valid
                )
                _increment_counts(
                    counters["MissingEndTimestampStartingCount"],
                    indexes,
                    start_valid & ~end_valid,
                )
                _increment_counts(
                    counters["NegativeIntervalStartingCount"],
                    indexes,
                    negative_interval,
                )
                _increment_counts(
                    counters["ZeroLengthIntervalStartingCount"],
                    indexes,
                    zero_interval,
                )
                _increment_counts(
                    counters["ValidPositiveIntervalStartingCount"],
                    indexes,
                    positive_interval,
                )
                _increment_counts(
                    counters["ReportedDurationCountAtStart"],
                    indexes,
                    start_valid & duration_valid,
                )
                selected_duration = start_valid & duration_valid
                if selected_duration.any():
                    np.add.at(
                        counters["ReportedDurationSumAtStartSeconds"],
                        indexes[selected_duration],
                        duration_values[selected_duration],
                    )

            if positive_interval.any():
                quality_counts["valid_interval_overlap_seconds"] += (
                    accumulate_interval_bins(
                        start_seconds,
                        end_seconds,
                        positive_interval,
                        DAY_SECONDS,
                        first_day,
                        daily_active_difference,
                        daily_overlap_difference,
                        daily_overlap_edges,
                    )
                )
                hourly_overlap_total = accumulate_interval_bins(
                    start_seconds,
                    end_seconds,
                    positive_interval,
                    HOUR_SECONDS,
                    first_hour,
                    hourly_active_difference,
                    hourly_overlap_difference,
                    hourly_overlap_edges,
                )
                if hourly_overlap_total != int(
                    np.sum(
                        end_seconds[positive_interval]
                        - start_seconds[positive_interval],
                        dtype=np.int64,
                    )
                ):
                    raise ValueError("Hourly interval overlap did not reconcile.")

            start_ids = start_cells[start_inside]
            end_ids = end_cells[end_inside]
            if len(start_ids):
                start_cell_count += np.bincount(
                    start_ids, minlength=GRID_CELL_COUNT
                )
            if len(end_ids):
                end_cell_count += np.bincount(
                    end_ids, minlength=GRID_CELL_COUNT
                )

            valid_start_duration = start_inside & duration_valid
            valid_duration_ids = start_cells[valid_start_duration]
            valid_duration_values = duration_values[valid_start_duration]
            if len(valid_duration_ids):
                duration_cell_count += np.bincount(
                    valid_duration_ids, minlength=GRID_CELL_COUNT
                )
                np.add.at(
                    duration_cell_sum,
                    valid_duration_ids,
                    valid_duration_values,
                )
                _append_duration_chunks(
                    duration_chunks,
                    valid_duration_ids,
                    valid_duration_values,
                )

            if not start_valid.all():
                quality_counts["spatial_start_without_start_date"] += int(
                    (start_inside & ~start_valid).sum()
                )
                quality_counts["spatial_end_without_start_date"] += int(
                    (end_inside & ~start_valid).sum()
                )
                quality_counts["valid_duration_without_start_date"] += int(
                    (valid_start_duration & ~start_valid).sum()
                )
                quality_counts["spatial_duration_sum_without_start_date"] += int(
                    duration_values[valid_start_duration & ~start_valid].sum()
                )

            observed_start = start_inside & start_valid
            observed_end = end_inside & start_valid
            if observed_start.any():
                encoded = (
                    start_cells[observed_start] * day_count
                    + day_indexes[observed_start]
                )
                _add_cell_daily_counts(daily_cells, encoded, 0)
            if observed_end.any():
                encoded = (
                    end_cells[observed_end] * day_count
                    + day_indexes[observed_end]
                )
                _add_cell_daily_counts(daily_cells, encoded, 1)

            daily_duration_mask = valid_start_duration & start_valid
            if daily_duration_mask.any():
                encoded = (
                    start_cells[daily_duration_mask] * day_count
                    + day_indexes[daily_duration_mask]
                )
                _add_cell_daily_durations(
                    daily_cells, encoded, duration_values[daily_duration_mask]
                )

            if start_valid.any():
                source_days[file_number - 1].update(
                    np.unique(day_indexes[start_valid]).tolist()
                )

            coordinate_flags = (
                missing_start_coordinate.sum(),
                missing_end_coordinate.sum(),
                (~start_coordinate_valid).sum(),
                (~end_coordinate_valid).sum(),
                _as_bool(frame, "start_coordinate_malformed").sum(),
                _as_bool(frame, "end_coordinate_malformed").sum(),
                _as_bool(frame, "start_coordinate_out_of_range").sum(),
                _as_bool(frame, "end_coordinate_out_of_range").sum(),
                start_outside_grid.sum(),
                end_outside_grid.sum(),
                (
                    start_coordinate_valid
                    & end_coordinate_valid
                    & (start_longitude == end_longitude)
                    & (start_latitude == end_latitude)
                ).sum(),
            )
            coordinate_source_counts[file_number - 1] += np.asarray(
                coordinate_flags, dtype=np.int64
            )

        if file_rows != parquet.metadata.num_rows:
            raise ValueError(
                f"Row count changed while scanning {path.name}: "
                f"{parquet.metadata.num_rows} vs {file_rows}."
            )
        if file_number % 25 == 0 or file_number == len(files):
            print(
                f"Scanned {file_number}/{len(files)} source reports "
                f"| {quality_counts['total_records']:,} records"
            )

    if quality_counts["total_records"] != total_rows:
        raise ValueError("Scanned record count does not match Parquet metadata.")
    if len(source_ids) != len(files):
        raise ValueError("Source report count does not match the input file count.")
    if any(len(days) != 1 for days in source_days.values()):
        raise ValueError("A source report maps to more than one observed start date.")
    observed_dates = {
        next(iter(days)) for days in source_days.values() if days
    }
    if len(observed_dates) != EXPECTED_OBSERVED_DATES:
        raise ValueError(
            f"Expected {EXPECTED_OBSERVED_DATES} observed dates; "
            f"found {len(observed_dates)}."
        )
    report_days = np.zeros(day_count, dtype=np.int64)
    for days in source_days.values():
        for day_index in days:
            report_days[day_index] += 1
    if not np.all(report_days[report_days > 0] == 1):
        raise ValueError(
            "Source reports do not map one-to-one to observed dates; "
            "cell report counts would be ambiguous."
        )

    daily_active, daily_overlap = finalize_interval_bins(
        daily_active_difference,
        daily_overlap_difference,
        daily_overlap_edges,
    )
    hourly_active, hourly_overlap = finalize_interval_bins(
        hourly_active_difference,
        hourly_overlap_difference,
        hourly_overlap_edges,
    )
    if int(daily_overlap.sum()) != quality_counts["valid_interval_overlap_seconds"]:
        raise ValueError("Daily interval overlap seconds do not reconcile.")
    if int(hourly_overlap.sum()) != quality_counts["valid_interval_overlap_seconds"]:
        raise ValueError("Hourly interval overlap seconds do not reconcile.")

    daily_frame = _temporal_frame(
        daily,
        daily_active,
        daily_overlap,
        first_day,
        DAY_SECONDS,
        report_days,
    )
    hourly_frame = _temporal_frame(
        hourly,
        hourly_active,
        hourly_overlap,
        first_hour,
        HOUR_SECONDS,
        report_days,
    )
    hourly_frame.insert(1, "EventDate", hourly_frame["TimeBinStart"].dt.normalize())
    hourly_frame.insert(2, "Hour", hourly_frame["TimeBinStart"].dt.hour.astype("int8"))

    spatial_daily_frame = _spatial_daily_frame(daily_cells, day_count, first_day)
    spatial_summary_frame = _spatial_summary_frame(
        start_cell_count,
        end_cell_count,
        duration_cell_count,
        duration_cell_sum,
        duration_chunks,
        daily_cells,
        day_count,
    )
    source_frame = _coordinate_source_frame(
        source_ids, source_record_counts, coordinate_source_counts
    )
    anomaly_summary = _coordinate_summary(source_frame)
    interval_summary = _interval_quality_frame(quality_counts)
    event_value_summary, event_value_daily = _event_value_frames(
        event_value_counts,
        event_value_daily_counts,
        first_day,
    )

    return {
        "daily": daily_frame,
        "hourly": hourly_frame,
        "spatial_daily": spatial_daily_frame,
        "spatial_summary": spatial_summary_frame,
        "source_quality": source_frame,
        "coordinate_summary": anomaly_summary,
        "interval_summary": interval_summary,
        "event_value_summary": event_value_summary,
        "event_value_daily": event_value_daily,
        "quality_counts": quality_counts,
        "source_ids": source_ids,
        "source_days": source_days,
        "report_days": report_days,
    }


def _temporal_frame(counters, active, overlap, first_bin, bin_seconds, reports_per_day):
    bin_indexes = first_bin + np.arange(len(active), dtype=np.int64)
    timestamps = pd.to_datetime(bin_indexes * bin_seconds, unit="s")
    frame = pd.DataFrame(
        {
            "TimeBinStart": timestamps,
            **counters,
            "ActiveEventCount": active,
            "IntervalOverlapSeconds": overlap,
        }
    )
    if bin_seconds == DAY_SECONDS:
        source_reports = reports_per_day
    elif bin_seconds == HOUR_SECONDS:
        source_reports = np.repeat(reports_per_day, 24)
    else:
        raise ValueError("Unsupported temporal bin size.")
    if len(source_reports) != len(frame):
        raise ValueError("Source report indicators do not match time bins.")
    frame["SourceReportCountOnDate"] = source_reports
    frame["HasSourceReport"] = source_reports > 0
    return frame


def _spatial_daily_frame(daily_cells, day_count, first_day):
    if not daily_cells:
        raise ValueError("No valid grid-cell observations were aggregated.")
    encoded_keys = np.array(sorted(daily_cells), dtype=np.int64)
    cell_ids = encoded_keys // day_count
    day_indexes = encoded_keys % day_count
    longitude, latitude = grid_cell_centers(cell_ids)
    values = np.array([daily_cells[int(key)] for key in encoded_keys], dtype=object)
    return pd.DataFrame(
        {
            "EventDate": pd.to_datetime(
                (first_day + day_indexes) * DAY_SECONDS, unit="s"
            ),
            "CellId": cell_ids,
            "LongitudeCenter": longitude,
            "LatitudeCenter": latitude,
            "EventCount": values[:, 0].astype(np.int64),
            "StartEndpointCount": values[:, 0].astype(np.int64),
            "EndEndpointCount": values[:, 1].astype(np.int64),
            "RecordedDurationCount": values[:, 2].astype(np.int64),
            "RecordedDurationSumSeconds": values[:, 3].astype(np.int64),
            "SourceReportCount": np.ones(len(values), dtype=np.int64),
            "ObservedDate": np.ones(len(values), dtype=bool),
        }
    )


def _spatial_summary_frame(
    start_count,
    end_count,
    duration_count,
    duration_sum,
    duration_chunks,
    daily_cells,
    day_count,
):
    populated = np.flatnonzero((start_count > 0) | (end_count > 0))
    longitude, latitude = grid_cell_centers(populated)
    observed_dates = np.zeros(GRID_CELL_COUNT, dtype=np.int64)
    for encoded_key, values in daily_cells.items():
        cell_id = encoded_key // day_count
        observed_dates[cell_id] += 1

    medians = np.full(len(populated), np.nan, dtype=np.float64)
    p90s = np.full(len(populated), np.nan, dtype=np.float64)
    means = np.full(len(populated), np.nan, dtype=np.float64)
    for output_index, cell_id in enumerate(populated):
        count = duration_count[cell_id]
        if not count:
            continue
        chunks = duration_chunks.get(int(cell_id))
        if not chunks:
            raise ValueError(f"Missing duration values for cell {cell_id}.")
        values = np.concatenate(chunks)
        if len(values) != count:
            raise ValueError(f"Duration count mismatch for cell {cell_id}.")
        means[output_index] = duration_sum[cell_id] / count
        medians[output_index], p90s[output_index] = np.quantile(
            values, [0.5, 0.9], method="linear"
        )

    return pd.DataFrame(
        {
            "CellId": populated,
            "LongitudeCenter": longitude,
            "LatitudeCenter": latitude,
            "EventCount": start_count[populated],
            "StartEndpointCount": start_count[populated],
            "EndEndpointCount": end_count[populated],
            "RecordedDurationCount": duration_count[populated],
            "RecordedDurationSumSeconds": duration_sum[populated],
            "MeanRecordedDurationSeconds": means,
            "MedianRecordedDurationSeconds": medians,
            "P90RecordedDurationSeconds": p90s,
            "ObservedDateCount": observed_dates[populated],
            "SourceReportCount": observed_dates[populated],
        }
    )


def _coordinate_source_frame(source_ids, record_counts, coordinate_counts):
    rows = []
    names = (
        "MissingStartCoordinateCount",
        "MissingEndCoordinateCount",
        "InvalidStartCoordinateCount",
        "InvalidEndCoordinateCount",
        "MalformedStartCoordinateCount",
        "MalformedEndCoordinateCount",
        "OutOfRangeStartCoordinateCount",
        "OutOfRangeEndCoordinateCount",
        "ValidStartOutsideGridCount",
        "ValidEndOutsideGridCount",
        "IdenticalValidEndpointCount",
    )
    for source_id in range(len(source_ids)):
        if source_id not in source_ids:
            raise ValueError(f"Missing source report ID {source_id}.")
        row = {
            "SourceFile": source_ids[source_id],
            "EventRecordCount": record_counts[source_id],
        }
        row.update(
            {
                name: int(value)
                for name, value in zip(names, coordinate_counts[source_id])
            }
        )
        rows.append(row)
    return pd.DataFrame.from_records(rows).sort_values("SourceFile").reset_index(drop=True)


def _coordinate_summary(source_frame):
    definitions = {
        "MissingStartCoordinateCount": "Records with a missing or blank original start-coordinate string.",
        "MissingEndCoordinateCount": "Records with a missing or blank original end-coordinate string.",
        "InvalidStartCoordinateCount": "Records whose start coordinate failed the cleaning validity check.",
        "InvalidEndCoordinateCount": "Records whose end coordinate failed the cleaning validity check.",
        "MalformedStartCoordinateCount": "Malformed start-coordinate candidates; not confirmed GPS failures.",
        "MalformedEndCoordinateCount": "Malformed end-coordinate candidates; not confirmed GPS failures.",
        "OutOfRangeStartCoordinateCount": "Start coordinates outside longitude/latitude ranges.",
        "OutOfRangeEndCoordinateCount": "End coordinates outside longitude/latitude ranges.",
        "ValidStartOutsideGridCount": "Valid start coordinates outside the existing 0.1-degree grid extent.",
        "ValidEndOutsideGridCount": "Valid end coordinates outside the existing 0.1-degree grid extent.",
        "IdenticalValidEndpointCount": "Identical valid endpoints; not evidence of a stationary device.",
    }
    return pd.DataFrame(
        [
            {
                "Metric": metric,
                "Count": int(source_frame[metric].sum()),
                "Interpretation": definition,
            }
            for metric, definition in definitions.items()
        ]
    )


def _event_value_frames(global_counts, daily_counts, first_day):
    rows = [
        {
            "EventValueStatus": "numeric",
            "EventValue": value,
            "EventCount": int(count),
        }
        for value, count in sorted(
            (key, count)
            for key, count in global_counts.items()
            if key is not None
        )
    ]
    missing_count = int(global_counts.get(None, 0))
    if missing_count:
        rows.append(
            {
                "EventValueStatus": "missing_or_nonnumeric",
                "EventValue": np.nan,
                "EventCount": missing_count,
            }
        )
    if not rows:
        raise ValueError("No EventValue records were summarized.")
    summary = pd.DataFrame.from_records(rows)

    daily_rows = [
        {
            "EventDate": pd.Timestamp(
                (first_day + day_index) * DAY_SECONDS, unit="s"
            ),
            "EventValueStatus": (
                "missing_or_nonnumeric" if value is None else "numeric"
            ),
            "EventValue": np.nan if value is None else value,
            "EventCount": int(count),
        }
        for (day_index, value), count in sorted(
            daily_counts.items(),
            key=lambda item: (
                item[0][0],
                item[0][1] is None,
                item[0][1] if item[0][1] is not None else 0,
            ),
        )
    ]
    return summary, pd.DataFrame.from_records(daily_rows)


def _interval_quality_frame(counts):
    entries = [
        ("TotalEventRecords", "total_records", "All input records."),
        ("ValidStartTimestampCount", "valid_start_timestamps", "Parsed start timestamp exists."),
        ("MissingStartTimestampCount", "missing_start_timestamps", "No start time; cannot be assigned to a temporal bin."),
        ("ValidEndTimestampCount", "valid_end_timestamps", "Parsed end timestamp exists."),
        ("MissingEndTimestampCount", "missing_end_timestamps", "No end time; interval activity is unknown."),
        ("MissingEndWithValidStartCount", "missing_end_with_valid_start", "Start exists, end is missing."),
        ("MissingStartWithValidEndCount", "missing_start_with_valid_end", "End exists, start is missing."),
        ("MissingBothTimestampsCount", "missing_both_timestamps", "Both interval timestamps are missing."),
        ("NegativeIntervalCount", "negative_intervals", "End precedes start; excluded from interval overlap."),
        ("ZeroLengthIntervalCount", "zero_length_intervals", "Equal start and end; zero overlap under half-open semantics."),
        ("ValidPositiveIntervalCount", "valid_positive_intervals", "Start and end exist, with end later than start."),
        ("ValidRecordedDurationCount", "valid_recorded_durations", "Nonnegative numeric reported duration; long durations retained."),
        ("MissingRecordedDurationCount", "missing_recorded_durations", "DurationSeconds is null or nonnumeric."),
        ("MalformedRecordedDurationCount", "malformed_recorded_durations", "Source duration was marked malformed."),
        ("NegativeRecordedDurationCount", "negative_recorded_durations", "Numeric reported duration below zero."),
        ("ValidDurationWithoutStartDateCount", "valid_duration_without_start_date", "Valid duration and start coordinate, but no start timestamp."),
        ("SpatialStartWithoutStartDateCount", "spatial_start_without_start_date", "Valid in-grid start coordinate, but no start timestamp."),
        ("SpatialEndWithoutStartDateCount", "spatial_end_without_start_date", "Valid in-grid end coordinate, but no start timestamp."),
        ("SpatialDurationSumWithoutStartDateSeconds", "spatial_duration_sum_without_start_date", "Recorded-duration seconds in start cells without a usable event-start date."),
        ("ValidIntervalOverlapSeconds", "valid_interval_overlap_seconds", "Timestamp-derived overlap seconds across valid positive intervals."),
    ]
    return pd.DataFrame(
        [
            {"Metric": label, "Count": int(counts[key]), "Definition": definition}
            for label, key, definition in entries
        ]
    )


def _grid_cell_id_from_center(longitude, latitude):
    longitude_index = np.rint(
        (longitude - LON_EDGES[0]) / GRID_SIZE - 0.5
    ).astype(np.int64)
    latitude_index = np.rint(
        (latitude - LAT_EDGES[0]) / GRID_SIZE - 0.5
    ).astype(np.int64)
    if (
        (longitude_index < 0).any()
        or (longitude_index >= len(LON_EDGES) - 1).any()
        or (latitude_index < 0).any()
        or (latitude_index >= len(LAT_EDGES) - 1).any()
    ):
        raise ValueError("An existing spatial aggregate cell falls outside the grid.")
    return grid_cell_ids(longitude_index, latitude_index)


def _validate_existing_grid(spatial_summary):
    path = TABLE_DIR / "spatial_event_density_grid.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Existing spatial grid table not found: {path}")
    existing = pd.read_csv(path)
    required = {
        "LongitudeCenter",
        "LatitudeCenter",
        "StartEventCount",
        "EndEventCount",
    }
    if not required.issubset(existing.columns):
        raise ValueError("Existing spatial grid table has an unexpected schema.")
    existing["CellId"] = _grid_cell_id_from_center(
        existing["LongitudeCenter"].to_numpy(dtype=np.float64),
        existing["LatitudeCenter"].to_numpy(dtype=np.float64),
    )
    if existing["CellId"].duplicated().any():
        raise ValueError("Existing spatial grid table has duplicate cell IDs.")
    actual = spatial_summary.set_index("CellId")
    expected = existing.set_index("CellId")
    if set(actual.index) != set(expected.index):
        raise ValueError("Dashboard grid cells do not match the existing 0.1-degree grid.")
    for actual_column, expected_column in (
        ("StartEndpointCount", "StartEventCount"),
        ("EndEndpointCount", "EndEventCount"),
    ):
        if not actual[actual_column].sort_index().equals(
            expected[expected_column].sort_index()
        ):
            raise ValueError(
                f"Dashboard {actual_column} does not match the existing grid."
            )

    high_cells_path = TABLE_DIR / "spatial_high_concentration_cells.csv"
    if not high_cells_path.is_file():
        raise FileNotFoundError(f"High-concentration cell table not found: {high_cells_path}")
    high = pd.read_csv(high_cells_path)
    high["CellId"] = _grid_cell_id_from_center(
        high["LongitudeCenter"].to_numpy(dtype=np.float64),
        high["LatitudeCenter"].to_numpy(dtype=np.float64),
    )
    high_actual = actual.loc[high["CellId"]]
    if (
        not np.array_equal(high_actual["StartEndpointCount"].to_numpy(), high["StartEventCount"].to_numpy())
        or not np.array_equal(high_actual["EndEndpointCount"].to_numpy(), high["EndEventCount"].to_numpy())
    ):
        raise ValueError("Dashboard high-cell endpoint totals do not reconcile.")
    return {
        "ExistingGridCellCount": len(existing),
        "ExistingGridStartEndpoints": int(existing["StartEventCount"].sum()),
        "ExistingGridEndEndpoints": int(existing["EndEventCount"].sum()),
        "HighCellStartEndpoints": int(high["StartEventCount"].sum()),
        "HighCellEndEndpoints": int(high["EndEventCount"].sum()),
    }


def _validation_rows(result, total_rows, grid_validation):
    counts = result["quality_counts"]
    checks = [
        ("Input row count", EXPECTED_TOTAL_ROWS, counts["total_records"]),
        ("Valid start timestamps", EXPECTED_TOTAL_ROWS, counts["valid_start_timestamps"]),
        ("Start endpoint records", EXPECTED_START_ENDPOINTS, counts["valid_start_timestamps"] and int(result["daily"]["StartEndpointCount"].sum())),
        ("End endpoint records", EXPECTED_END_ENDPOINTS, int(result["daily"]["EndEndpointCount"].sum())),
        ("Observed source dates", EXPECTED_OBSERVED_DATES, int(result["daily"]["HasSourceReport"].sum())),
        ("Existing grid start endpoints", grid_validation["ExistingGridStartEndpoints"], int(result["spatial_summary"]["StartEndpointCount"].sum())),
        ("Existing grid end endpoints", grid_validation["ExistingGridEndEndpoints"], int(result["spatial_summary"]["EndEndpointCount"].sum())),
        ("High-cell start endpoints", 6_152_041, grid_validation["HighCellStartEndpoints"]),
        ("High-cell end endpoints", 7_508_535, grid_validation["HighCellEndEndpoints"]),
        ("Interval overlap seconds, daily", counts["valid_interval_overlap_seconds"], int(result["daily"]["IntervalOverlapSeconds"].sum())),
        ("Interval overlap seconds, hourly", counts["valid_interval_overlap_seconds"], int(result["hourly"]["IntervalOverlapSeconds"].sum())),
        ("Numeric EventValue records", EXPECTED_NUMERIC_EVENT_VALUES, int(result["event_value_summary"].loc[result["event_value_summary"]["EventValueStatus"].eq("numeric"), "EventCount"].sum())),
        ("EventValue distribution total", EXPECTED_TOTAL_ROWS, int(result["event_value_summary"]["EventCount"].sum())),
        ("EventValue daily total", total_rows - counts["missing_start_timestamps"], int(result["event_value_daily"]["EventCount"].sum())),
        ("Spatial daily event count", int(result["spatial_summary"]["EventCount"].sum()) - counts["spatial_start_without_start_date"], int(result["spatial_daily"]["EventCount"].sum())),
        ("Spatial daily start endpoints", int(result["spatial_summary"]["StartEndpointCount"].sum()) - counts["spatial_start_without_start_date"], int(result["spatial_daily"]["StartEndpointCount"].sum())),
        ("Spatial daily end endpoints with valid start date", int(result["spatial_summary"]["EndEndpointCount"].sum()) - counts["spatial_end_without_start_date"], int(result["spatial_daily"]["EndEndpointCount"].sum())),
        ("Spatial daily duration count with valid start date", int(result["spatial_summary"]["RecordedDurationCount"].sum()) - counts["valid_duration_without_start_date"], int(result["spatial_daily"]["RecordedDurationCount"].sum())),
        ("Spatial daily duration sum with valid start date", int(result["spatial_summary"]["RecordedDurationSumSeconds"].sum()) - counts["spatial_duration_sum_without_start_date"], int(result["spatial_daily"]["RecordedDurationSumSeconds"].sum())),
    ]
    rows = []
    for check, expected, actual in checks:
        rows.append(
            {
                "Check": check,
                "Expected": int(expected),
                "Actual": int(actual),
                "Passed": int(expected) == int(actual),
            }
        )
    if not all(row["Passed"] for row in rows):
        failed = [row for row in rows if not row["Passed"]]
        raise ValueError(f"Dashboard aggregate validation failed: {failed}")
    if total_rows != counts["total_records"]:
        raise ValueError("Input metadata and scanned row counts differ.")
    return pd.DataFrame(rows)


def _write_outputs(output_dir, result, input_metadata, total_rows, grid_validation):
    validation = _validation_rows(result, total_rows, grid_validation)

    result["spatial_summary"].to_csv(
        output_dir / "spatial_cell_summary.csv", index=False
    )
    result["spatial_daily"].to_parquet(
        output_dir / "spatial_cell_daily.parquet",
        index=False,
        compression="zstd",
    )
    result["daily"].to_parquet(
        output_dir / "temporal_daily.parquet",
        index=False,
        compression="zstd",
    )
    result["hourly"].to_parquet(
        output_dir / "temporal_hourly.parquet",
        index=False,
        compression="zstd",
    )
    result["event_value_summary"].to_csv(
        output_dir / "event_value_distribution.csv", index=False
    )
    result["event_value_daily"].to_parquet(
        output_dir / "event_value_daily.parquet",
        index=False,
        compression="zstd",
    )
    result["coordinate_summary"].to_csv(
        output_dir / "coordinate_anomaly_summary.csv", index=False
    )
    result["source_quality"].to_csv(
        output_dir / "coordinate_anomaly_by_source.csv", index=False
    )
    result["interval_summary"].to_csv(
        output_dir / "interval_quality_summary.csv", index=False
    )
    validation.to_csv(output_dir / "validation_summary.csv", index=False)

    metadata = {
        "script": "src/09_dashboard_data_preparation.py",
        "script_version": SCRIPT_VERSION,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "input_directory": "data/processed/engineered_parquet",
        "input_file_count": len(input_metadata),
        "input_record_count": total_rows,
        "input_files": input_metadata,
        "grid": {
            "size_degrees": GRID_SIZE,
            "longitude_min": float(LON_EDGES[0]),
            "longitude_max": float(LON_EDGES[-1]),
            "latitude_min": float(LAT_EDGES[0]),
            "latitude_max": float(LAT_EDGES[-1]),
            "cell_assignment": "Existing 0.1-degree grid; left-closed bins, final edge included.",
        },
        "spatial_metric_definitions": {
            "EventCount": "Records with a valid start coordinate assigned to the start-coordinate cell.",
            "StartEndpointCount": "Valid start-coordinate observations in the cell.",
            "EndEndpointCount": "Valid end-coordinate observations in the cell.",
            "RecordedDuration": "Nonnegative numeric DurationSeconds associated with valid start coordinates; outliers retained.",
            "ObservedDateCount": "Distinct event-start dates with a valid start or end coordinate in the cell.",
            "SourceReportCount": "Distinct source reports contributing at least one valid endpoint to the cell.",
        },
        "temporal_bins": {
            "daily": "Calendar-day bins [00:00, next 00:00), using naive timestamps from source data.",
            "hourly": "Calendar-hour bins [hour start, next hour), using naive timestamps from source data.",
            "EventStartCount": "Records with valid EventStartTimestamp in the bin.",
            "ActiveEventCount": "Records with valid positive timestamp intervals overlapping the bin.",
            "IntervalOverlapSeconds": "Sum of max(0, min(event_end, bin_end) - max(event_start, bin_start)) for valid positive intervals.",
            "invalid_intervals": "Missing timestamps, negative intervals, and zero-length intervals are reported separately and excluded from active overlap.",
            "HasSourceReport": "At least one source report has a valid event start date in the calendar date.",
        },
        "event_value": {
            "numeric_event_count": int(result["quality_counts"]["numeric_event_values"]),
            "missing_or_nonnumeric_event_count": int(
                result["quality_counts"]["missing_or_nonnumeric_event_values"]
            ),
            "numeric_outside_0_29_count": int(
                result["quality_counts"]["event_values_outside_expected_range"]
            ),
            "unit": "Unconfirmed; display as raw EventValue only.",
        },
        "limitations": [
            "Event records are not unique devices or unique outages; no device identifier exists.",
            "No-event or unobserved cells/dates do not establish healthy coverage.",
            "Recorded duration sums and interval overlap sums are record-based and may overlap; neither is unique outage time.",
            "Coordinate anomaly flags are candidates for investigation, not confirmed GPS failures.",
            "EventValue units remain unconfirmed; these aggregates do not interpret EventValue.",
        ],
        "validation_totals": {
            "input_records": total_rows,
            "source_reports": len(input_metadata),
            "observed_start_dates": EXPECTED_OBSERVED_DATES,
            "grid_cells": grid_validation["ExistingGridCellCount"],
            "grid_start_endpoints": grid_validation["ExistingGridStartEndpoints"],
            "grid_end_endpoints": grid_validation["ExistingGridEndEndpoints"],
            "high_cell_start_endpoints": grid_validation["HighCellStartEndpoints"],
            "high_cell_end_endpoints": grid_validation["HighCellEndEndpoints"],
            "valid_interval_overlap_seconds": result["quality_counts"]["valid_interval_overlap_seconds"],
        },
    }
    (output_dir / "dashboard_aggregate_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _validate_serialized_outputs(output_dir):
    for name in OUTPUT_FILES:
        path = output_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Missing or empty dashboard output: {path}")
    expected_rows = {
        "spatial_cell_summary.csv": 4_034,
        "coordinate_anomaly_by_source.csv": EXPECTED_FILE_COUNT,
        "temporal_daily.parquet": None,
        "temporal_hourly.parquet": None,
        "spatial_cell_daily.parquet": None,
        "event_value_daily.parquet": None,
    }
    for name, expected in expected_rows.items():
        path = output_dir / name
        if path.suffix == ".parquet":
            actual = pq.ParquetFile(path).metadata.num_rows
        else:
            actual = len(pd.read_csv(path))
        if expected is not None and actual != expected:
            raise ValueError(f"{name} expected {expected} rows, found {actual}.")

    daily = pq.ParquetFile(output_dir / "temporal_daily.parquet")
    hourly = pq.ParquetFile(output_dir / "temporal_hourly.parquet")
    if daily.metadata.num_rows > 500 or hourly.metadata.num_rows > 20_000:
        raise ValueError("Temporal output unexpectedly exceeds calendar-bin bounds.")
    if pq.ParquetFile(output_dir / "event_value_daily.parquet").metadata.num_rows > 20_000:
        raise ValueError("EventValue daily output unexpectedly exceeds calendar-bin bounds.")

    daily_sums = _parquet_column_sums(
        output_dir / "temporal_daily.parquet",
        (
            "EventStartCount",
            "StartEndpointCount",
            "EndEndpointCount",
            "IntervalOverlapSeconds",
        ),
    )
    hourly_sums = _parquet_column_sums(
        output_dir / "temporal_hourly.parquet",
        (
            "EventStartCount",
            "StartEndpointCount",
            "EndEndpointCount",
            "IntervalOverlapSeconds",
        ),
    )
    expected_temporal = {
        "EventStartCount": EXPECTED_TOTAL_ROWS,
        "StartEndpointCount": EXPECTED_START_ENDPOINTS,
        "EndEndpointCount": EXPECTED_END_ENDPOINTS,
    }
    for column, expected in expected_temporal.items():
        if daily_sums[column] != expected or hourly_sums[column] != expected:
            raise ValueError(f"Serialized temporal {column} totals do not reconcile.")
    if daily_sums["IntervalOverlapSeconds"] != hourly_sums["IntervalOverlapSeconds"]:
        raise ValueError("Serialized daily and hourly interval overlaps differ.")

    value_summary = pd.read_csv(output_dir / "event_value_distribution.csv")
    if (
        int(value_summary["EventCount"].sum()) != EXPECTED_TOTAL_ROWS
        or int(
            value_summary.loc[
                value_summary["EventValueStatus"].eq("numeric"), "EventCount"
            ].sum()
        )
        != EXPECTED_NUMERIC_EVENT_VALUES
    ):
        raise ValueError("Serialized EventValue distribution does not reconcile.")
    event_value_daily_sum = _parquet_column_sums(
        output_dir / "event_value_daily.parquet", ("EventCount",)
    )["EventCount"]
    if event_value_daily_sum != EXPECTED_TOTAL_ROWS:
        raise ValueError("Serialized daily EventValue counts do not reconcile.")

    spatial_summary = pd.read_csv(output_dir / "spatial_cell_summary.csv")
    grid_validation = _validate_existing_grid(spatial_summary)
    if (
        int(spatial_summary["EventCount"].sum())
        != grid_validation["ExistingGridStartEndpoints"]
    ):
        raise ValueError("Serialized spatial event counts do not reconcile.")

    validation = pd.read_csv(output_dir / "validation_summary.csv")
    if not validation["Passed"].astype(bool).all():
        raise ValueError("Serialized validation summary contains failed checks.")


def _parquet_column_sums(path, columns):
    totals = {column: 0 for column in columns}
    for batch in pq.ParquetFile(path).iter_batches(
        batch_size=BATCH_SIZE,
        columns=list(columns),
    ):
        for column, values in zip(columns, batch.columns):
            totals[column] += int(values.to_numpy(zero_copy_only=False).sum())
    return totals


def _validate_existing_output(input_metadata, allow_script_version_mismatch=False):
    missing = [name for name in OUTPUT_FILES if not (OUTPUT_DIR / name).is_file()]
    if missing:
        raise FileExistsError(
            "Dashboard aggregate output is partial; refusing to overwrite: "
            + ", ".join(missing)
        )
    metadata = json.loads(
        (OUTPUT_DIR / "dashboard_aggregate_metadata.json").read_text(
            encoding="utf-8"
        )
    )
    if metadata.get("input_files") != input_metadata:
        raise ValueError(
            "Existing dashboard aggregates were built from different input files; "
            "refusing to overwrite."
        )
    if (
        metadata.get("script_version") != SCRIPT_VERSION
        and not allow_script_version_mismatch
    ):
        raise ValueError(
            "Existing dashboard aggregates use a different preparation-script "
            "version; rerun with --refresh to regenerate them."
        )
    _validate_serialized_outputs(OUTPUT_DIR)
    print(
        f"Existing dashboard aggregates are complete and validated: {OUTPUT_DIR}"
    )


def main(refresh=False):
    files = sorted(ENGINEERED_DIR.glob("*.parquet"))
    if len(files) != EXPECTED_FILE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FILE_COUNT} engineered Parquet files; found {len(files)}."
        )
    _check_manifest(files)
    bounds = _timestamp_bounds(files)
    total_rows, _, _, _, input_metadata = bounds

    if OUTPUT_DIR.exists():
        if not refresh:
            _validate_existing_output(input_metadata)
            return
        _validate_existing_output(
            input_metadata,
            allow_script_version_mismatch=True,
        )
        existing_names = {path.name for path in OUTPUT_DIR.iterdir()}
        if existing_names != set(OUTPUT_FILES):
            raise FileExistsError(
                "Refusing to refresh a dashboard output directory containing "
                "unexpected files."
            )
    if STAGING_DIR.exists():
        raise FileExistsError(
            f"Staging directory already exists; inspect it before rerunning: {STAGING_DIR}"
        )

    print(
        f"Preparing dashboard aggregates from {len(files)} Parquet files "
        f"and {total_rows:,} records."
    )
    STAGING_DIR.mkdir(parents=True, exist_ok=False)
    try:
        result = _scan_inputs(files, bounds)
        grid_validation = _validate_existing_grid(result["spatial_summary"])
        _write_outputs(
            STAGING_DIR, result, input_metadata, total_rows, grid_validation
        )
        _validate_serialized_outputs(STAGING_DIR)
        if OUTPUT_DIR.exists():
            for name in OUTPUT_FILES:
                (STAGING_DIR / name).replace(OUTPUT_DIR / name)
            STAGING_DIR.rmdir()
        else:
            STAGING_DIR.replace(OUTPUT_DIR)
    except Exception:
        if STAGING_DIR.exists():
            shutil.rmtree(STAGING_DIR)
        raise

    print("Dashboard data preparation and validation passed.")
    print(f"Output directory: {OUTPUT_DIR}")
    for name in OUTPUT_FILES:
        path = OUTPUT_DIR / name
        rows = (
            pq.ParquetFile(path).metadata.num_rows
            if path.suffix == ".parquet"
            else len(pd.read_csv(path))
            if path.suffix == ".csv"
            else 1
        )
        print(f"{name}: {rows:,} rows | {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Regenerate a complete existing dashboard output set after validation.",
    )
    main(refresh=parser.parse_args().refresh)
