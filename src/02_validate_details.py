
from pathlib import Path
from collections import Counter

import pandas as pd
import pyarrow.parquet as pq


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent
PARQUET_DIR = PROJECT_DIR / "data/interim/raw_parquet"
OUTPUT_DIR = PROJECT_DIR / "data/interim"

BATCH_SIZE = 250_000
DURATION_TOLERANCE_SECONDS = 1

VALIDATION_COLUMNS = (
    "EventStartDate",
    "EventStartTime",
    "EventEndDate",
    "EventEndTime",
    "TotalDuration",
    "StartLongLat",
    "EndLongLat",
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

parquet_files = sorted(PARQUET_DIR.glob("*.parquet"))

if not parquet_files:
    raise FileNotFoundError("No Parquet files found.")


# ============================================================
# HELPERS
# ============================================================

def clean_string(series):
    """Convert a column to trimmed strings."""
    return series.astype("string").str.strip()


def parse_coordinates(series):
    """
    Parse coordinates stored as:
        longitude , latitude

    Returns:
        longitude, latitude, malformed, out_of_range
    """

    values = clean_string(series)

    # Extract two numeric values separated by a comma.
    extracted = values.str.extract(
        r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))"
        r"\s*,\s*"
        r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$"
    )

    longitude = pd.to_numeric(extracted[0], errors="coerce")
    latitude = pd.to_numeric(extracted[1], errors="coerce")

    missing = values.isna() | values.eq("")

    malformed = (
        ~missing
        & (longitude.isna() | latitude.isna())
    )

    out_of_range = (
        longitude.notna()
        & latitude.notna()
        & (
            ~longitude.between(-180, 180)
            | ~latitude.between(-90, 90)
        )
    )

    return longitude, latitude, malformed, out_of_range


def parse_timestamps(dates, times):
    """Combine date and time strings into timestamps."""

    date_values = clean_string(dates)
    time_values = clean_string(times)
    combined = date_values + " " + time_values

    parsed = pd.to_datetime(
        combined,
        format="%d/%m/%Y %H:%M:%S",
        errors="coerce"
    )

    # Preserve support for other valid date layouts without penalizing the
    # common fixed-format path.
    fallback_needed = parsed.isna() & combined.notna() & combined.ne("")
    if fallback_needed.any():
        parsed.loc[fallback_needed] = pd.to_datetime(
            combined.loc[fallback_needed],
            format="mixed",
            dayfirst=True,
            errors="coerce"
        )

    return parsed


def parse_duration(series):
    """
    Parse HH:MM:SS durations.

    Unlike time-of-day parsing, this supports hours > 23.
    """

    values = clean_string(series)

    parts = values.str.extract(
        r"^(\d+):([0-5]\d):([0-5]\d)$"
    )

    hours = pd.to_numeric(parts[0], errors="coerce")
    minutes = pd.to_numeric(parts[1], errors="coerce")
    seconds = pd.to_numeric(parts[2], errors="coerce")

    total_seconds = (
        hours * 3600
        + minutes * 60
        + seconds
    )

    malformed = (
        values.notna()
        & values.ne("")
        & total_seconds.isna()
    )

    return total_seconds, malformed


# ============================================================
# GLOBAL COUNTERS
# ============================================================

total_rows = 0

stats = Counter()
event_type_counts = Counter()

duplicate_count = 0
duplicate_batches = 0

duration_above_24h = 0

coordinate_combinations = Counter()

file_count = 0


# ============================================================
# PROCESS PARQUET FILES
# ============================================================

print(f"Scanning {len(parquet_files)} Parquet files...")

for file_index, path in enumerate(parquet_files, start=1):

    parquet_file = pq.ParquetFile(path)

    file_rows = parquet_file.metadata.num_rows
    total_rows += file_rows

    file_count += 1

    batch_columns = [
        column for column in VALIDATION_COLUMNS
        if column in parquet_file.schema.names
    ]

    if "EventType" in parquet_file.schema.names:
        batch_columns.append("EventType")

    for batch in parquet_file.iter_batches(
        batch_size=BATCH_SIZE,
        columns=batch_columns
    ):

        df = batch.to_pandas()

        rows = len(df)

        # ----------------------------------------------------
        # 1. DUPLICATE CHECK (WITHIN EACH BATCH)
        # ----------------------------------------------------

        duplicates = int(df.duplicated().sum())

        duplicate_count += duplicates

        if duplicates:
            duplicate_batches += 1

        # ----------------------------------------------------
        # 2. COORDINATE VALIDATION
        # ----------------------------------------------------

        start_lon, start_lat, start_bad, start_range = (
            parse_coordinates(df["StartLongLat"])
        )

        end_lon, end_lat, end_bad, end_range = (
            parse_coordinates(df["EndLongLat"])
        )

        start_missing = (
            df["StartLongLat"].isna()
            | clean_string(df["StartLongLat"]).eq("")
        )

        end_missing = (
            df["EndLongLat"].isna()
            | clean_string(df["EndLongLat"]).eq("")
        )

        start_valid = (
            ~start_missing
            & ~start_bad
            & ~start_range
        )

        end_valid = (
            ~end_missing
            & ~end_bad
            & ~end_range
        )

        stats["start_missing"] += int(start_missing.sum())
        stats["end_missing"] += int(end_missing.sum())

        stats["start_malformed"] += int(start_bad.sum())
        stats["end_malformed"] += int(end_bad.sum())

        stats["start_out_of_range"] += int(start_range.sum())
        stats["end_out_of_range"] += int(end_range.sum())

        stats["start_valid"] += int(start_valid.sum())
        stats["end_valid"] += int(end_valid.sum())

        coordinate_combinations["both_valid"] += int(
            (start_valid & end_valid).sum()
        )

        coordinate_combinations["start_only"] += int(
            (start_valid & ~end_valid).sum()
        )

        coordinate_combinations["end_only"] += int(
            (~start_valid & end_valid).sum()
        )

        coordinate_combinations["neither_valid"] += int(
            (~start_valid & ~end_valid).sum()
        )

        # ----------------------------------------------------
        # 3. TIMESTAMP VALIDATION
        # ----------------------------------------------------

        start_timestamp = parse_timestamps(
            df["EventStartDate"],
            df["EventStartTime"]
        )

        end_timestamp = parse_timestamps(
            df["EventEndDate"],
            df["EventEndTime"]
        )

        start_invalid = start_timestamp.isna()
        end_invalid = end_timestamp.isna()

        stats["start_timestamp_invalid"] += int(
            start_invalid.sum()
        )

        stats["end_timestamp_invalid"] += int(
            end_invalid.sum()
        )

        comparable_timestamps = (
            start_timestamp.notna()
            & end_timestamp.notna()
        )

        negative_intervals = (
            comparable_timestamps
            & (end_timestamp < start_timestamp)
        )

        stats["negative_intervals"] += int(
            negative_intervals.sum()
        )

        elapsed_seconds = (
            end_timestamp - start_timestamp
        ).dt.total_seconds()

        # ----------------------------------------------------
        # 4. DURATION VALIDATION
        # ----------------------------------------------------

        duration_seconds, duration_malformed = (
            parse_duration(df["TotalDuration"])
        )

        stats["duration_missing"] += int(
            df["TotalDuration"].isna().sum()
        )

        stats["duration_malformed"] += int(
            duration_malformed.sum()
        )

        duration_above_24h += int(
            (duration_seconds > 86400).sum()
        )

        comparable_duration = (
            duration_seconds.notna()
            & comparable_timestamps
            & ~negative_intervals
        )

        duration_difference = (
            duration_seconds - elapsed_seconds
        ).abs()

        duration_mismatch = (
            comparable_duration
            & (
                duration_difference
                > DURATION_TOLERANCE_SECONDS
            )
        )

        stats["duration_comparable"] += int(
            comparable_duration.sum()
        )

        stats["duration_mismatch"] += int(
            duration_mismatch.sum()
        )

        # ----------------------------------------------------
        # 5. EVENT TYPE INVESTIGATION
        # ----------------------------------------------------

        if "EventType" in df.columns:

            values = clean_string(df["EventType"])

            counts = values.value_counts(dropna=False)

            for value, count in counts.items():

                label = (
                    "<MISSING>"
                    if pd.isna(value) or value == ""
                    else str(value)
                )

                event_type_counts[label] += int(count)

        # ----------------------------------------------------
        # PROGRESS
        # ----------------------------------------------------

    if file_index % 25 == 0:
        print(
            f"Processed {file_index}/{len(parquet_files)} files."
        )


# ============================================================
# GENERATE VALIDATION REPORTS
# ============================================================

def percentage(value):
    if total_rows == 0:
        return 0

    return round(value / total_rows * 100, 4)


report_rows = []

for name, count in stats.items():

    report_rows.append({
        "check": name,
        "count": count,
        "percentage": percentage(count)
    })


report_df = pd.DataFrame(report_rows)

report_df.to_csv(
    OUTPUT_DIR / "detailed_validation_report.csv",
    index=False
)


# Coordinate combinations
coordinate_rows = []

for category, count in coordinate_combinations.items():

    coordinate_rows.append({
        "coordinate_category": category,
        "records": count,
        "percentage": percentage(count)
    })


coordinate_df = pd.DataFrame(coordinate_rows)

coordinate_df.to_csv(
    OUTPUT_DIR / "coordinate_completeness_report.csv",
    index=False
)


# EventType distribution
event_type_df = pd.DataFrame(
    [
        {
            "EventType": value,
            "records": count
        }
        for value, count in event_type_counts.items()
    ]
)

event_type_df.to_csv(
    OUTPUT_DIR / "event_type_distribution.csv",
    index=False
)


# Summary
print("\n========== DETAILED VALIDATION SUMMARY ==========")

print("Parquet files:", file_count)
print("Total records:", total_rows)

print("\n--- Coordinate validation ---")

for name in [
    "start_missing",
    "end_missing",
    "start_malformed",
    "end_malformed",
    "start_out_of_range",
    "end_out_of_range",
    "start_valid",
    "end_valid"
]:

    count = stats[name]

    print(
        f"{name}: {count:,} ({percentage(count)}%)"
    )


print("\n--- Coordinate completeness ---")

for name, count in coordinate_combinations.items():

    print(
        f"{name}: {count:,} ({percentage(count)}%)"
    )


print("\n--- Timestamp validation ---")

for name in [
    "start_timestamp_invalid",
    "end_timestamp_invalid",
    "negative_intervals"
]:

    count = stats[name]

    print(
        f"{name}: {count:,} ({percentage(count)}%)"
    )


print("\n--- Duration validation ---")

for name in [
    "duration_missing",
    "duration_malformed",
    "duration_comparable",
    "duration_mismatch"
]:

    count = stats[name]

    print(
        f"{name}: {count:,} ({percentage(count)}%)"
    )


print(
    "\nDurations exceeding 24 hours:",
    f"{duration_above_24h:,}"
)

print("\n--- Duplicate check ---")

print(
    "Exact duplicates within batches:",
    f"{duplicate_count:,}"
)

print(
    "Batches containing duplicates:",
    f"{duplicate_batches:,}"
)

print("\n--- EventType distribution ---")

if event_type_df.empty:
    print("No EventType values found.")
else:
    print(event_type_df.to_string(index=False))


print("\n--- Generated reports ---")

print(OUTPUT_DIR / "detailed_validation_report.csv")
print(OUTPUT_DIR / "coordinate_completeness_report.csv")
print(OUTPUT_DIR / "event_type_distribution.csv")

print("\nDetailed validation completed.")
