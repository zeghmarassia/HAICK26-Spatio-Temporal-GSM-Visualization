"""Clean ingested GSM event data without discarding source records."""

from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq


PROJECT_DIR = Path(__file__).resolve().parent.parent
PARQUET_DIR = PROJECT_DIR / "data/interim/raw_parquet"
OUTPUT_DIR = PROJECT_DIR / "data/processed/cleaned_parquet"
REPORT_PATH = PROJECT_DIR / "data/processed/cleaning_report.csv"
SUMMARY_PATH = PROJECT_DIR / "data/processed/cleaning_summary.csv"
DURATION_TOLERANCE_SECONDS = 1


def clean_string(series):
    """Trim text and represent empty strings as missing values."""
    values = series.astype("string").str.strip()
    return values.mask(values.eq(""))


def parse_coordinates(series):
    """Parse and validate a 'longitude , latitude' coordinate string."""
    values = clean_string(series)

    extracted = values.str.extract(
        r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+)?)"
        r"\s*,\s*"
        r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)?)$"
    )

    longitude = pd.to_numeric(extracted[0], errors="coerce")
    latitude = pd.to_numeric(extracted[1], errors="coerce")

    valid = (
        longitude.between(-180, 180)
        & latitude.between(-90, 90)
    )

    malformed = (
        values.notna()
        & values.ne("")
        & (longitude.isna() | latitude.isna())
    )
    out_of_range = (
        longitude.notna()
        & latitude.notna()
        & ~valid
    )

    longitude = longitude.where(valid)
    latitude = latitude.where(valid)

    return longitude, latitude, malformed, out_of_range


def parse_timestamp(dates, times):
    """Combine date and time strings into a day-first timestamp."""
    date_values = clean_string(dates)
    time_values = clean_string(times)
    combined = date_values + " " + time_values

    parsed = pd.to_datetime(
        combined,
        format="%d/%m/%Y %H:%M:%S",
        errors="coerce"
    )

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
    """Parse elapsed HH:MM:SS values, including durations above 24 hours."""
    values = clean_string(series)
    parts = values.str.extract(r"^(\d+):([0-5]\d):([0-5]\d)$")

    hours = pd.to_numeric(parts[0], errors="coerce")
    minutes = pd.to_numeric(parts[1], errors="coerce")
    seconds = pd.to_numeric(parts[2], errors="coerce")

    total_seconds = hours * 3600 + minutes * 60 + seconds
    malformed = values.notna() & total_seconds.isna()

    return total_seconds, malformed


def clean_batch(df):
    """Add normalized fields and quality flags to one Parquet batch."""
    exact_duplicate = df.duplicated()
    cleaned = df.copy()

    text_columns = [
        column for column in cleaned.columns
        if pd.api.types.is_string_dtype(cleaned[column])
    ]
    for column in text_columns:
        cleaned[column] = clean_string(cleaned[column])

    start_lon, start_lat, start_malformed, start_out_of_range = (
        parse_coordinates(cleaned["StartLongLat"])
        if "StartLongLat" in cleaned.columns
        else (pd.Series(index=cleaned.index, dtype="float64"),) * 4
    )
    end_lon, end_lat, end_malformed, end_out_of_range = (
        parse_coordinates(cleaned["EndLongLat"])
        if "EndLongLat" in cleaned.columns
        else (pd.Series(index=cleaned.index, dtype="float64"),) * 4
    )

    cleaned["StartLongitude"] = start_lon
    cleaned["StartLatitude"] = start_lat
    cleaned["EndLongitude"] = end_lon
    cleaned["EndLatitude"] = end_lat

    start_missing = (
        start_lon.isna() | start_lat.isna()
        if "StartLongLat" in cleaned.columns
        else pd.Series(True, index=cleaned.index)
    )
    end_missing = (
        end_lon.isna() | end_lat.isna()
        if "EndLongLat" in cleaned.columns
        else pd.Series(True, index=cleaned.index)
    )

    cleaned["start_coordinate_valid"] = ~start_missing
    cleaned["end_coordinate_valid"] = ~end_missing
    cleaned["start_coordinate_malformed"] = start_malformed
    cleaned["end_coordinate_malformed"] = end_malformed
    cleaned["start_coordinate_out_of_range"] = start_out_of_range
    cleaned["end_coordinate_out_of_range"] = end_out_of_range

    if "EventStartDate" in cleaned.columns and "EventStartTime" in cleaned.columns:
        cleaned["EventStartTimestamp"] = parse_timestamp(
            cleaned["EventStartDate"], cleaned["EventStartTime"]
        )
    else:
        cleaned["EventStartTimestamp"] = pd.Series(pd.NaT, index=cleaned.index)

    if "EventEndDate" in cleaned.columns and "EventEndTime" in cleaned.columns:
        cleaned["EventEndTimestamp"] = parse_timestamp(
            cleaned["EventEndDate"], cleaned["EventEndTime"]
        )
    else:
        cleaned["EventEndTimestamp"] = pd.Series(pd.NaT, index=cleaned.index)

    cleaned["start_timestamp_valid"] = cleaned["EventStartTimestamp"].notna()
    cleaned["end_timestamp_valid"] = cleaned["EventEndTimestamp"].notna()
    cleaned["negative_interval"] = (
        cleaned["start_timestamp_valid"]
        & cleaned["end_timestamp_valid"]
        & (cleaned["EventEndTimestamp"] < cleaned["EventStartTimestamp"])
    )

    if "TotalDuration" in cleaned.columns:
        cleaned["DurationSeconds"], cleaned["duration_malformed"] = parse_duration(
            cleaned["TotalDuration"]
        )
    else:
        cleaned["DurationSeconds"] = pd.Series(index=cleaned.index, dtype="float64")
        cleaned["duration_malformed"] = pd.Series(False, index=cleaned.index)

    elapsed_seconds = (
        cleaned["EventEndTimestamp"] - cleaned["EventStartTimestamp"]
    ).dt.total_seconds()

    comparable_duration = (
        cleaned["DurationSeconds"].notna()
        & cleaned["start_timestamp_valid"]
        & cleaned["end_timestamp_valid"]
        & ~cleaned["negative_interval"]
    )

    cleaned["duration_comparable"] = comparable_duration
    cleaned["duration_mismatch"] = (
        comparable_duration
        & (cleaned["DurationSeconds"] - elapsed_seconds).abs()
        .gt(DURATION_TOLERANCE_SECONDS)
    )

    cleaned["exact_duplicate"] = exact_duplicate

    return cleaned


def main():
    parquet_files = sorted(PARQUET_DIR.glob("*.parquet"))
    if not parquet_files:
        raise FileNotFoundError(f"No Parquet files found in: {PARQUET_DIR}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_rows = []
    total_rows = 0

    print(f"Cleaning {len(parquet_files)} Parquet files...")

    for index, path in enumerate(parquet_files, start=1):
        parquet_file = pq.ParquetFile(path)
        file_rows = parquet_file.metadata.num_rows
        total_rows += file_rows

        frames = []
        for batch in parquet_file.iter_batches(batch_size=250_000):
            frames.append(clean_batch(batch.to_pandas()))

        cleaned = pd.concat(frames, ignore_index=True)
        output_path = OUTPUT_DIR / path.name
        cleaned.to_parquet(output_path, index=False, compression="snappy")

        report_rows.append({
            "source_parquet": path.name,
            "rows": len(cleaned),
            "missing_start_coordinates": int((~cleaned["start_coordinate_valid"]).sum()),
            "missing_end_coordinates": int((~cleaned["end_coordinate_valid"]).sum()),
            "invalid_start_timestamps": int((~cleaned["start_timestamp_valid"]).sum()),
            "invalid_end_timestamps": int((~cleaned["end_timestamp_valid"]).sum()),
            "negative_intervals": int(cleaned["negative_interval"].sum()),
            "duration_missing": int(cleaned["DurationSeconds"].isna().sum()),
            "duration_malformed": int(cleaned["duration_malformed"].sum()),
            "duration_mismatch": int(cleaned["duration_mismatch"].sum()),
            "exact_duplicates": int(cleaned["exact_duplicate"].sum()),
        })

        if index % 25 == 0:
            print(f"Processed {index}/{len(parquet_files)} files.")

    report_df = pd.DataFrame(report_rows)
    report_df.to_csv(REPORT_PATH, index=False)

    numeric_columns = [
        column for column in report_df.columns
        if column not in {"source_parquet"}
    ]
    summary_df = pd.DataFrame([{
        "source_files": len(parquet_files),
        "input_rows": total_rows,
        "output_rows": int(report_df["rows"].sum()),
        **{
            column: int(report_df[column].sum())
            for column in numeric_columns
            if column != "rows"
        }
    }])
    summary_df.to_csv(SUMMARY_PATH, index=False)

    print("\n========== CLEANING SUMMARY ==========")
    print(f"Source files: {len(parquet_files)}")
    print(f"Input rows: {total_rows:,}")
    print(f"Output rows: {cleaned_rows(report_df):,}")
    print(f"Cleaned Parquet: {OUTPUT_DIR}")
    print(f"Cleaning report: {REPORT_PATH}")
    print(f"Cleaning summary: {SUMMARY_PATH}")


def cleaned_rows(report_df):
    """Return the total row count from a cleaning report."""
    return int(report_df["rows"].sum())


if __name__ == "__main__":
    main()
