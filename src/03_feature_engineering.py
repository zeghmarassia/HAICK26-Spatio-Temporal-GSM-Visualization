"""Create dashboard-ready features from cleaned GSM Parquet files."""

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


PROJECT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = PROJECT_DIR / "data" / "processed" / "cleaned_parquet"
ENGINEERED_DIR = PROJECT_DIR / "data" / "processed" / "engineered_parquet"
BATCH_SIZE = 100_000

EXPECTED_FILE_COUNT = 334
EXPECTED_TOTAL_ROWS = 16_113_835
EXPECTED_START_POINTS = 12_710_547
EXPECTED_END_POINTS = 16_096_862
EXPECTED_BOTH_ENDPOINTS = 12_710_154
EXPECTED_DURATION_CATEGORIES = 16_113_725

DURATION_BINS = [0, 60, 300, 900, 3600, 86400, float("inf")]
DURATION_LABELS = [
    "Under 1 minute",
    "1-5 minutes",
    "5-15 minutes",
    "15-60 minutes",
    "1-24 hours",
    "Over 24 hours",
]

FEATURE_COLUMNS = (
    "EventDate",
    "EventYear",
    "EventMonth",
    "EventDay",
    "EventHour",
    "EventWeekday",
    "EventWeekdayName",
    "IsWeekend",
    "DurationCategory",
    "StartPointAvailable",
    "EndPointAvailable",
    "EndpointSeparationKm",
)


def haversine_km(lon1, lat1, lon2, lat2):
    """Return great-circle distances in kilometres for longitude/latitude pairs."""
    earth_radius_km = 6371.0088
    lon1, lat1, lon2, lat2 = np.radians([lon1, lat1, lon2, lat2])
    delta_lon = lon2 - lon1
    delta_lat = lat2 - lat1
    haversine = (
        np.sin(delta_lat / 2) ** 2
        + np.cos(lat1)
        * np.cos(lat2)
        * np.sin(delta_lon / 2) ** 2
    )
    return 2 * earth_radius_km * np.arcsin(np.sqrt(np.clip(haversine, 0, 1)))


def engineer_batch(df):
    """Add temporal, duration, endpoint-availability, and separation features."""
    required_columns = {
        "EventStartTimestamp",
        "DurationSeconds",
        "negative_interval",
        "duration_malformed",
        "start_coordinate_valid",
        "end_coordinate_valid",
        "StartLongitude",
        "StartLatitude",
        "EndLongitude",
        "EndLatitude",
    }
    missing_columns = required_columns.difference(df.columns)
    if missing_columns:
        raise ValueError(
            "Cleaned batch is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    df = df.copy()
    timestamp = df["EventStartTimestamp"]
    df["EventDate"] = timestamp.dt.date
    df["EventYear"] = timestamp.dt.year.astype("Int16")
    df["EventMonth"] = timestamp.dt.month.astype("Int8")
    df["EventDay"] = timestamp.dt.day.astype("Int8")
    df["EventHour"] = timestamp.dt.hour.astype("Int8")
    df["EventWeekday"] = timestamp.dt.day_of_week.astype("Int8")
    df["EventWeekdayName"] = timestamp.dt.day_name().astype("string")
    df["IsWeekend"] = timestamp.dt.day_of_week.isin([5, 6]).astype(bool)

    duration = pd.to_numeric(df["DurationSeconds"], errors="coerce")
    invalid_duration = (
        duration.isna()
        | duration.lt(0)
        | df["negative_interval"].fillna(False).astype(bool)
        | df["duration_malformed"].fillna(False).astype(bool)
    )
    categories = pd.cut(
        duration,
        bins=DURATION_BINS,
        labels=DURATION_LABELS,
        right=False,
    ).astype("string")
    categories.loc[invalid_duration] = pd.NA
    df["DurationCategory"] = categories

    start_available = df["start_coordinate_valid"].fillna(False).astype(bool)
    end_available = df["end_coordinate_valid"].fillna(False).astype(bool)
    df["StartPointAvailable"] = start_available
    df["EndPointAvailable"] = end_available

    both_valid = (start_available & end_available).to_numpy(dtype=bool)
    separation = np.full(len(df), np.nan, dtype=np.float64)
    if both_valid.any():
        coordinates = [
            df[column].to_numpy(dtype=np.float64, na_value=np.nan)
            for column in (
                "StartLongitude",
                "StartLatitude",
                "EndLongitude",
                "EndLatitude",
            )
        ]
        if not np.isfinite(np.column_stack(coordinates)[both_valid]).all():
            raise ValueError("A valid endpoint pair contains a missing coordinate.")
        separation[both_valid] = haversine_km(
            coordinates[0][both_valid],
            coordinates[1][both_valid],
            coordinates[2][both_valid],
            coordinates[3][both_valid],
        )
    df["EndpointSeparationKm"] = separation
    return df


def validate_engineered_outputs(input_files):
    """Reconcile engineered files, row counts, feature fields, and key totals."""
    manifest_path = ENGINEERED_DIR / "feature_engineering_manifest.csv"
    output_files = sorted(ENGINEERED_DIR.glob("*.parquet"))
    expected_names = {path.name for path in input_files}
    actual_names = {path.name for path in output_files}
    if actual_names != expected_names:
        raise ValueError(
            f"Engineered Parquet file set differs from inputs: "
            f"{len(actual_names)} outputs vs {len(expected_names)} inputs."
        )
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Feature manifest not found: {manifest_path}")

    manifest = pd.read_csv(manifest_path)
    if (
        len(manifest) != len(input_files)
        or set(manifest["source_file"]) != expected_names
        or not manifest["status"].eq("success").all()
    ):
        raise ValueError("Feature manifest does not reconcile to all input files.")

    counts = {
        "rows": 0,
        "EventDate": 0,
        "EventYear": 0,
        "EventMonth": 0,
        "EventDay": 0,
        "EventHour": 0,
        "EventWeekday": 0,
        "EventWeekdayName": 0,
        "IsWeekend": 0,
        "DurationCategory": 0,
        "StartPointAvailable": 0,
        "EndPointAvailable": 0,
        "EndpointSeparationKm": 0,
    }

    for input_file in input_files:
        output_file = ENGINEERED_DIR / input_file.name
        input_parquet = pq.ParquetFile(input_file)
        output_parquet = pq.ParquetFile(output_file)
        if output_parquet.metadata.num_rows != input_parquet.metadata.num_rows:
            raise ValueError(f"Row count changed in {output_file.name}.")
        missing = set(FEATURE_COLUMNS).difference(output_parquet.schema.names)
        if missing:
            raise ValueError(
                f"{output_file.name} is missing features: "
                + ", ".join(sorted(missing))
            )
        removed_columns = set(input_parquet.schema.names).difference(
            output_parquet.schema.names
        )
        if removed_columns:
            raise ValueError(
                f"{output_file.name} dropped source columns: "
                + ", ".join(sorted(removed_columns))
            )
        manifest_rows = manifest.loc[
            manifest["source_file"].eq(input_file.name), "rows_processed"
        ]
        if len(manifest_rows) != 1 or int(manifest_rows.iloc[0]) != input_parquet.metadata.num_rows:
            raise ValueError(f"Manifest row count changed for {input_file.name}.")

        validation_columns = list(FEATURE_COLUMNS)
        for batch in output_parquet.iter_batches(
            batch_size=BATCH_SIZE,
            columns=validation_columns,
        ):
            df = batch.to_pandas()
            counts["rows"] += len(df)
            for column in (
                "EventDate",
                "EventYear",
                "EventMonth",
                "EventDay",
                "EventHour",
                "EventWeekday",
                "EventWeekdayName",
                "IsWeekend",
                "DurationCategory",
                "EndpointSeparationKm",
            ):
                counts[column] += int(df[column].notna().sum())
            counts["StartPointAvailable"] += int(
                df["StartPointAvailable"].fillna(False).sum()
            )
            counts["EndPointAvailable"] += int(
                df["EndPointAvailable"].fillna(False).sum()
            )

    expected_counts = {
        "rows": EXPECTED_TOTAL_ROWS,
        "EventDate": EXPECTED_TOTAL_ROWS,
        "EventYear": EXPECTED_TOTAL_ROWS,
        "EventMonth": EXPECTED_TOTAL_ROWS,
        "EventDay": EXPECTED_TOTAL_ROWS,
        "EventHour": EXPECTED_TOTAL_ROWS,
        "EventWeekday": EXPECTED_TOTAL_ROWS,
        "EventWeekdayName": EXPECTED_TOTAL_ROWS,
        "IsWeekend": EXPECTED_TOTAL_ROWS,
        "DurationCategory": EXPECTED_DURATION_CATEGORIES,
        "StartPointAvailable": EXPECTED_START_POINTS,
        "EndPointAvailable": EXPECTED_END_POINTS,
        "EndpointSeparationKm": EXPECTED_BOTH_ENDPOINTS,
    }
    mismatches = {
        name: (counts[name], expected)
        for name, expected in expected_counts.items()
        if counts[name] != expected
    }
    if mismatches:
        raise ValueError(f"Engineered feature validation failed: {mismatches}")
    return counts


def main():
    input_files = sorted(CLEANED_DIR.glob("*.parquet"))
    if len(input_files) != EXPECTED_FILE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FILE_COUNT} cleaned Parquet files; "
            f"found {len(input_files)} in {CLEANED_DIR}."
        )

    input_rows = sum(
        pq.ParquetFile(path).metadata.num_rows for path in input_files
    )
    if input_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_ROWS:,} cleaned rows; found {input_rows:,}."
        )

    if ENGINEERED_DIR.exists() and any(ENGINEERED_DIR.iterdir()):
        output_files = list(ENGINEERED_DIR.glob("*.parquet"))
        manifest_path = ENGINEERED_DIR / "feature_engineering_manifest.csv"
        if len(output_files) == EXPECTED_FILE_COUNT and manifest_path.is_file():
            counts = validate_engineered_outputs(input_files)
            print("Existing engineered outputs are complete and validated; no files were rewritten.")
            print(f"Files: {len(output_files):,} | Rows: {counts['rows']:,}")
            return
        raise FileExistsError(
            f"Output directory is not empty and is not a complete validated "
            f"dataset: {ENGINEERED_DIR}. No files were overwritten."
        )

    ENGINEERED_DIR.mkdir(parents=True, exist_ok=True)
    manifest_rows = []
    total_rows = 0

    for file_number, input_file in enumerate(input_files, start=1):
        output_file = ENGINEERED_DIR / input_file.name
        temporary_file = output_file.with_suffix(output_file.suffix + ".tmp")
        if output_file.exists() or temporary_file.exists():
            raise FileExistsError(
                f"Output already exists for {input_file.name}; no files were overwritten."
            )

        input_parquet = pq.ParquetFile(input_file)
        writer = None
        file_rows = 0
        try:
            for batch in input_parquet.iter_batches(batch_size=BATCH_SIZE):
                engineered = pa.Table.from_pandas(
                    engineer_batch(batch.to_pandas()),
                    preserve_index=False,
                )
                if writer is None:
                    writer = pq.ParquetWriter(
                        temporary_file,
                        engineered.schema,
                        compression="snappy",
                    )
                writer.write_table(engineered)
                file_rows += engineered.num_rows
        finally:
            if writer is not None:
                writer.close()

        if file_rows != input_parquet.metadata.num_rows:
            raise ValueError(
                f"Rows changed while processing {input_file.name}: "
                f"{input_parquet.metadata.num_rows} input vs {file_rows} output."
            )
        if pq.ParquetFile(temporary_file).metadata.num_rows != file_rows:
            raise ValueError(f"Parquet output row count failed for {input_file.name}.")
        temporary_file.replace(output_file)
        total_rows += file_rows
        manifest_rows.append(
            {
                "source_file": input_file.name,
                "rows_processed": file_rows,
                "status": "success",
            }
        )

        if file_number % 25 == 0 or file_number == len(input_files):
            print(
                f"Processed {file_number}/{len(input_files)} files "
                f"| Rows: {total_rows:,}"
            )

    if total_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_ROWS:,} engineered rows; "
            f"processed {total_rows:,}."
        )

    manifest_path = ENGINEERED_DIR / "feature_engineering_manifest.csv"
    temporary_manifest = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
    if manifest_path.exists() or temporary_manifest.exists():
        raise FileExistsError(f"Feature manifest already exists: {manifest_path}")
    pd.DataFrame(manifest_rows).to_csv(temporary_manifest, index=False)
    temporary_manifest.replace(manifest_path)

    counts = validate_engineered_outputs(input_files)
    print("\nFEATURE ENGINEERING VALIDATION PASSED")
    print(f"Input files: {len(input_files):,}")
    print(f"Output files: {EXPECTED_FILE_COUNT:,}")
    print(f"Rows preserved: {counts['rows']:,}")
    print(f"Valid start points: {counts['StartPointAvailable']:,}")
    print(f"Valid end points: {counts['EndPointAvailable']:,}")
    print(f"Valid endpoint separations: {counts['EndpointSeparationKm']:,}")
    print(f"Classified durations: {counts['DurationCategory']:,}")
    print(f"Output directory: {ENGINEERED_DIR}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
