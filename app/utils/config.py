"""Centralized repository and dashboard-data paths."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
AGGREGATE_DIRECTORY = (
    PROJECT_ROOT / "data" / "processed" / "dashboard_aggregates"
)
METADATA_PATH = AGGREGATE_DIRECTORY / "dashboard_aggregate_metadata.json"

AGGREGATE_FILES = {
    "spatial_cell_summary.csv": "spatial_cell_summary.csv",
    "spatial_cell_daily.parquet": "spatial_cell_daily.parquet",
    "temporal_daily.parquet": "temporal_daily.parquet",
    "temporal_hourly.parquet": "temporal_hourly.parquet",
    "event_value_distribution.csv": "event_value_distribution.csv",
    "event_value_daily.parquet": "event_value_daily.parquet",
    "coordinate_anomaly_summary.csv": "coordinate_anomaly_summary.csv",
    "coordinate_anomaly_by_source.csv": "coordinate_anomaly_by_source.csv",
    "interval_quality_summary.csv": "interval_quality_summary.csv",
    "validation_summary.csv": "validation_summary.csv",
}

AGGREGATE_REQUIRED_COLUMNS = {
    "spatial_cell_summary.csv": (
        "CellId",
        "LongitudeCenter",
        "LatitudeCenter",
        "EventCount",
        "StartEndpointCount",
        "EndEndpointCount",
        "RecordedDurationCount",
        "RecordedDurationSumSeconds",
        "MeanRecordedDurationSeconds",
        "MedianRecordedDurationSeconds",
        "P90RecordedDurationSeconds",
        "ObservedDateCount",
        "SourceReportCount",
    ),
    "spatial_cell_daily.parquet": (
        "EventDate",
        "CellId",
        "LongitudeCenter",
        "LatitudeCenter",
        "EventCount",
        "StartEndpointCount",
        "EndEndpointCount",
        "RecordedDurationCount",
        "RecordedDurationSumSeconds",
        "SourceReportCount",
        "ObservedDate",
    ),
    "temporal_daily.parquet": (
        "TimeBinStart",
        "EventStartCount",
        "ActiveEventCount",
        "IntervalOverlapSeconds",
        "SourceReportCountOnDate",
        "HasSourceReport",
    ),
    "temporal_hourly.parquet": (
        "TimeBinStart",
        "EventDate",
        "Hour",
        "EventStartCount",
        "ActiveEventCount",
        "IntervalOverlapSeconds",
        "SourceReportCountOnDate",
        "HasSourceReport",
    ),
    "event_value_distribution.csv": (
        "EventValueStatus",
        "EventValue",
        "EventCount",
    ),
    "event_value_daily.parquet": (
        "EventDate",
        "EventValueStatus",
        "EventValue",
        "EventCount",
    ),
    "coordinate_anomaly_summary.csv": ("Metric", "Count", "Interpretation"),
    "coordinate_anomaly_by_source.csv": (
        "SourceFile",
        "EventRecordCount",
        "MissingStartCoordinateCount",
        "MissingEndCoordinateCount",
        "InvalidStartCoordinateCount",
        "InvalidEndCoordinateCount",
    ),
    "interval_quality_summary.csv": ("Metric", "Count", "Definition"),
    "validation_summary.csv": ("Check", "Expected", "Actual", "Passed"),
}


def aggregate_path(name: str) -> Path:
    """Resolve a known Phase 2 aggregate under the repository root."""
    try:
        filename = AGGREGATE_FILES[name]
    except KeyError as exc:
        raise ValueError(f"Unknown dashboard aggregate: {name}") from exc
    return AGGREGATE_DIRECTORY / filename
