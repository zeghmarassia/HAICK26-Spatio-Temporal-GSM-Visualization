"""Run coordinate-completeness and temporal EDA, then inventory EDA artifacts."""

from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import pyarrow.dataset as ds


PROJECT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = PROJECT_DIR / "data" / "processed" / "cleaned_parquet"
FIGURE_DIR = PROJECT_DIR / "docs" / "figures"
TABLE_DIR = PROJECT_DIR / "docs" / "tables"
BATCH_SIZE = 250_000

EXPECTED_TOTAL_RECORDS = 16_113_835
EXPECTED_BOTH_VALID = 12_710_154
EXPECTED_START_VALID = 12_710_547
EXPECTED_END_VALID = 16_096_862
EXPECTED_IDENTICAL_ENDPOINTS = 461_753
EXPECTED_OBSERVED_DATES = 334

COORDINATE_CATEGORIES = (
    "Both coordinates valid",
    "Start only valid",
    "End only valid",
    "Neither coordinate valid",
)

COORDINATE_TABLES = (
    "coordinate_completeness.csv",
    "coordinate_quality.csv",
    "coordinate_completeness_by_description.csv",
)
TEMPORAL_TABLES = (
    "temporal_quality_summary.csv",
    "temporal_by_year.csv",
    "temporal_by_month.csv",
    "temporal_by_weekday.csv",
    "temporal_by_hour.csv",
    "temporal_by_day.csv",
)
COORDINATE_FIGURES = (
    "eda_coordinate_completeness_categories.png",
    "eda_coordinate_validity.png",
    "eda_coordinate_completeness_by_description.png",
    "eda_identical_coordinates.png",
    "eda_coordinate_missingness.png",
)
TEMPORAL_FIGURES = (
    "eda_temporal_monthly.png",
    "eda_temporal_weekday.png",
    "eda_temporal_hourly.png",
    "eda_temporal_daily.png",
    "eda_temporal_yearly.png",
)


def coordinate_batch_summary(frame):
    """Summarize coordinate completeness and validity for one cleaned batch."""
    start_valid = frame["start_coordinate_valid"].fillna(False).astype(bool)
    end_valid = frame["end_coordinate_valid"].fillna(False).astype(bool)
    start_malformed = frame["start_coordinate_malformed"].fillna(False).astype(bool)
    end_malformed = frame["end_coordinate_malformed"].fillna(False).astype(bool)
    start_out_of_range = frame["start_coordinate_out_of_range"].fillna(False).astype(bool)
    end_out_of_range = frame["end_coordinate_out_of_range"].fillna(False).astype(bool)

    category_masks = {
        COORDINATE_CATEGORIES[0]: start_valid & end_valid,
        COORDINATE_CATEGORIES[1]: start_valid & ~end_valid,
        COORDINATE_CATEGORIES[2]: ~start_valid & end_valid,
        COORDINATE_CATEGORIES[3]: ~start_valid & ~end_valid,
    }
    categories = Counter(
        {name: int(mask.sum()) for name, mask in category_masks.items()}
    )
    quality = Counter(
        {
            "Start valid": int(start_valid.sum()),
            "Start malformed": int(start_malformed.sum()),
            "Start out of range": int(start_out_of_range.sum()),
            "Start missing": int(
                (~(start_valid | start_malformed | start_out_of_range)).sum()
            ),
            "End valid": int(end_valid.sum()),
            "End malformed": int(end_malformed.sum()),
            "End out of range": int(end_out_of_range.sum()),
            "End missing": int(
                (~(end_valid | end_malformed | end_out_of_range)).sum()
            ),
        }
    )

    descriptions = (
        frame["EventDescription"]
        .astype("string")
        .fillna("<MISSING>")
        .str.strip()
    )
    description_counts = Counter(descriptions.value_counts().to_dict())
    description_categories = Counter()
    for category, mask in category_masks.items():
        counts = descriptions[mask].value_counts()
        description_categories.update(
            {
                (str(description), category): int(count)
                for description, count in counts.items()
            }
        )

    identical = (
        category_masks[COORDINATE_CATEGORIES[0]]
        & frame["StartLongitude"].eq(frame["EndLongitude"])
        & frame["StartLatitude"].eq(frame["EndLatitude"])
    )
    return categories, quality, description_counts, description_categories, int(identical.sum())


def temporal_batch_summary(values):
    """Return temporal frequency counters and timestamp bounds for one batch."""
    timestamps = pd.to_datetime(values, errors="coerce")
    valid = timestamps.dropna()
    if valid.empty:
        return {
            "total": len(timestamps),
            "valid": 0,
            "missing": len(timestamps),
            "minimum": None,
            "maximum": None,
            "year": Counter(),
            "month": Counter(),
            "weekday": Counter(),
            "hour": Counter(),
            "day": Counter(),
        }
    return {
        "total": len(timestamps),
        "valid": len(valid),
        "missing": int(timestamps.isna().sum()),
        "minimum": valid.min(),
        "maximum": valid.max(),
        "year": Counter(valid.dt.year.value_counts().to_dict()),
        "month": Counter(
            valid.dt.to_period("M").astype(str).value_counts().to_dict()
        ),
        "weekday": Counter(valid.dt.day_name().value_counts().to_dict()),
        "hour": Counter(valid.dt.hour.value_counts().to_dict()),
        "day": Counter(
            valid.dt.strftime("%Y-%m-%d").value_counts().to_dict()
        ),
    }


def _output_paths():
    outputs = [TABLE_DIR / name for name in COORDINATE_TABLES + TEMPORAL_TABLES]
    outputs.extend(FIGURE_DIR / name for name in COORDINATE_FIGURES + TEMPORAL_FIGURES)
    return outputs


def _validate_existing_outputs():
    outputs = _output_paths()
    existing = [path for path in outputs if path.exists()]
    if not existing:
        return False
    if len(existing) != len(outputs):
        raise FileExistsError(
            "Some Step 11-12 outputs already exist. Refusing to overwrite "
            "a partial output set."
        )

    completeness = pd.read_csv(TABLE_DIR / COORDINATE_TABLES[0])
    completeness_counts = dict(
        zip(completeness["category"], completeness["count"].astype(int))
    )
    if completeness_counts != {
        "Both coordinates valid": EXPECTED_BOTH_VALID,
        "Start only valid": 393,
        "End only valid": 3_386_708,
        "Neither coordinate valid": 16_580,
    }:
        raise ValueError("Existing coordinate completeness table failed validation.")

    quality = pd.read_csv(TABLE_DIR / COORDINATE_TABLES[1]).set_index("coordinate")
    expected_quality = {
        "Start": (3_403_186, 102, 0, EXPECTED_START_VALID),
        "End": (16_862, 111, 0, EXPECTED_END_VALID),
    }
    for coordinate, expected in expected_quality.items():
        actual = tuple(
            int(quality.loc[coordinate, column])
            for column in ("missing", "malformed", "out_of_range", "valid")
        )
        if actual != expected:
            raise ValueError(f"Existing {coordinate} coordinate quality failed validation.")

    description = pd.read_csv(TABLE_DIR / COORDINATE_TABLES[2])
    if int(description["total_records"].sum()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Existing coordinate-description table failed validation.")

    temporal_quality = pd.read_csv(TABLE_DIR / TEMPORAL_TABLES[0])
    if (
        len(temporal_quality) != 1
        or int(temporal_quality.loc[0, "total_records"]) != EXPECTED_TOTAL_RECORDS
        or int(temporal_quality.loc[0, "valid_start_timestamps"])
        != EXPECTED_TOTAL_RECORDS
        or int(temporal_quality.loc[0, "missing_or_invalid_timestamps"]) != 0
    ):
        raise ValueError("Existing temporal-quality table failed validation.")

    for name in TEMPORAL_TABLES[1:]:
        summary = pd.read_csv(TABLE_DIR / name)
        if int(summary["event_count"].sum()) != EXPECTED_TOTAL_RECORDS:
            raise ValueError(f"Existing temporal table failed validation: {name}")
    daily = pd.read_csv(TABLE_DIR / TEMPORAL_TABLES[-1])
    if len(daily) != EXPECTED_OBSERVED_DATES:
        raise ValueError("Existing daily temporal table has an unexpected date count.")
    if any(path.stat().st_size == 0 for path in outputs if path.suffix == ".png"):
        raise ValueError("At least one existing Step 11-12 figure is empty.")
    return True


def _check_output_paths():
    outputs = _output_paths()
    existing = [path for path in outputs if path.exists()]
    temporary = [path.with_suffix(path.suffix + ".tmp") for path in outputs]
    existing.extend(path for path in temporary if path.exists())
    if existing:
        raise FileExistsError(
            "Refusing to overwrite existing Step 11-12 outputs: "
            + ", ".join(str(path) for path in existing)
        )


def _write_csv(frame, path):
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def _save_figure(figure, name):
    path = FIGURE_DIR / name
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    figure.savefig(temporary, format="png", bbox_inches="tight")
    plt.close(figure)
    temporary.replace(path)


def run_step_11(dataset):
    coordinate_counts = Counter()
    quality_counts = Counter()
    description_counts = Counter()
    description_categories = Counter()
    identical_endpoints = 0
    total_records = 0

    columns = [
        "EventDescription",
        "start_coordinate_valid",
        "end_coordinate_valid",
        "start_coordinate_malformed",
        "end_coordinate_malformed",
        "start_coordinate_out_of_range",
        "end_coordinate_out_of_range",
        "StartLongitude",
        "StartLatitude",
        "EndLongitude",
        "EndLatitude",
    ]
    for batch in dataset.to_batches(columns=columns, batch_size=BATCH_SIZE):
        frame = batch.to_pandas()
        total_records += len(frame)
        categories, quality, descriptions, grouped, identical = (
            coordinate_batch_summary(frame)
        )
        coordinate_counts.update(categories)
        quality_counts.update(quality)
        description_counts.update(descriptions)
        description_categories.update(grouped)
        identical_endpoints += identical

    if total_records != EXPECTED_TOTAL_RECORDS:
        raise ValueError(f"Step 11 scanned {total_records:,} records.")
    if sum(coordinate_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Coordinate-completeness categories do not reconcile.")
    expected_counts = {
        "Both coordinates valid": EXPECTED_BOTH_VALID,
        "Start valid": EXPECTED_START_VALID,
        "End valid": EXPECTED_END_VALID,
        "Identical endpoints": EXPECTED_IDENTICAL_ENDPOINTS,
    }
    actual_counts = {
        **coordinate_counts,
        "Identical endpoints": identical_endpoints,
        **quality_counts,
    }
    for name, expected in expected_counts.items():
        if actual_counts[name] != expected:
            raise ValueError(
                f"Step 11 {name}: expected {expected:,}, "
                f"found {actual_counts[name]:,}."
            )
    for prefix in ("Start", "End"):
        quality_total = sum(
            quality_counts[f"{prefix} {quality}"]
            for quality in ("valid", "missing", "malformed", "out of range")
        )
        if quality_total != EXPECTED_TOTAL_RECORDS:
            raise ValueError(f"{prefix} coordinate-quality counts do not reconcile.")

    completeness_summary = pd.DataFrame(
        [
            {
                "category": category,
                "count": coordinate_counts[category],
                "percentage": (
                    100 * coordinate_counts[category] / total_records
                ),
            }
            for category in COORDINATE_CATEGORIES
        ]
    )
    quality_summary = pd.DataFrame(
        [
            {
                "coordinate": prefix,
                "missing": quality_counts[f"{prefix} missing"],
                "malformed": quality_counts[f"{prefix} malformed"],
                "out_of_range": quality_counts[f"{prefix} out of range"],
                "valid": quality_counts[f"{prefix} valid"],
            }
            for prefix in ("Start", "End")
        ]
    )
    description_summary = pd.DataFrame(
        [
            {
                "EventDescription": description,
                "total_records": count,
                **{
                    category: description_categories[(description, category)]
                    for category in COORDINATE_CATEGORIES
                },
            }
            for description, count in description_counts.items()
        ]
    ).sort_values("total_records", ascending=False)
    description_summary["both_valid_percentage"] = (
        100
        * description_summary[COORDINATE_CATEGORIES[0]]
        / description_summary["total_records"]
    )
    description_summary["spatially_eligible"] = description_summary[
        COORDINATE_CATEGORIES[0]
    ]

    _write_csv(completeness_summary, TABLE_DIR / COORDINATE_TABLES[0])
    _write_csv(quality_summary, TABLE_DIR / COORDINATE_TABLES[1])
    _write_csv(description_summary, TABLE_DIR / COORDINATE_TABLES[2])

    plt.style.use("seaborn-v0_8-whitegrid")
    plt.rcParams.update({"figure.dpi": 120, "savefig.dpi": 160})

    plot_data = completeness_summary.sort_values("count")
    figure, axis = plt.subplots(figsize=(10, 6))
    bars = axis.barh(
        plot_data["category"],
        plot_data["count"],
        color=["#E45756", "#F2CF5B", "#72B7B2", "#4C78A8"],
    )
    axis.set_title("Coordinate Completeness Across All Events")
    axis.set_xlabel("Number of events")
    axis.set_ylabel("Coordinate completeness category")
    axis.ticklabel_format(axis="x", style="plain")
    for bar, percentage in zip(bars, plot_data["percentage"]):
        axis.text(
            bar.get_width(),
            bar.get_y() + bar.get_height() / 2,
            f"  {percentage:.2f}%",
            va="center",
        )
    figure.tight_layout()
    _save_figure(figure, COORDINATE_FIGURES[0])

    quality_plot = quality_summary.set_index("coordinate")[
        ["valid", "missing", "malformed", "out_of_range"]
    ]
    figure, axis = plt.subplots(figsize=(10, 6))
    quality_plot.plot(
        kind="bar",
        ax=axis,
        color=["#72B7B2", "#E45756", "#F2CF5B", "#B279A2"],
    )
    axis.set_title("Start and End Coordinate Quality")
    axis.set_xlabel("Coordinate field")
    axis.set_ylabel("Number of events")
    axis.ticklabel_format(axis="y", style="plain")
    axis.legend(title="Quality classification")
    axis.tick_params(axis="x", rotation=0)
    figure.tight_layout()
    _save_figure(figure, COORDINATE_FIGURES[1])

    top_descriptions = description_summary.head(15).set_index("EventDescription")
    figure, axis = plt.subplots(figsize=(12, 7))
    top_descriptions[list(COORDINATE_CATEGORIES)].plot(
        kind="barh",
        stacked=True,
        ax=axis,
        color=["#4C78A8", "#F2CF5B", "#72B7B2", "#E45756"],
    )
    axis.set_title("Coordinate Completeness by Event Description")
    axis.set_xlabel("Number of events")
    axis.set_ylabel("Event description")
    axis.ticklabel_format(axis="x", style="plain")
    axis.legend(title="Coordinate category", loc="lower right")
    figure.tight_layout()
    _save_figure(figure, COORDINATE_FIGURES[2])

    different_endpoints = (
        coordinate_counts["Both coordinates valid"] - identical_endpoints
    )
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.bar(
        ["Identical event endpoints", "Different event endpoints"],
        [identical_endpoints, different_endpoints],
        color=["#F2CF5B", "#4C78A8"],
    )
    axis.set_title("Identical vs Different Valid Event Endpoints")
    axis.set_ylabel("Number of events")
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, COORDINATE_FIGURES[3])

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.bar(
        ["Start coordinates", "End coordinates"],
        [quality_counts["Start missing"], quality_counts["End missing"]],
        color=["#E45756", "#72B7B2"],
    )
    axis.set_title("Missing Coordinate Values")
    axis.set_ylabel("Number of missing values")
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, COORDINATE_FIGURES[4])

    print("STEP 11: coordinate completeness reconciled")
    print(completeness_summary.to_string(index=False))
    print(quality_summary.to_string(index=False))
    print(f"Identical valid event endpoints: {identical_endpoints:,}")


def run_step_12(dataset):
    year_counts = Counter()
    month_counts = Counter()
    weekday_counts = Counter()
    hour_counts = Counter()
    daily_counts = Counter()
    total_records = 0
    valid_timestamps = 0
    missing_timestamps = 0
    minimum_timestamp = None
    maximum_timestamp = None

    for batch in dataset.to_batches(
        columns=["EventStartTimestamp"],
        batch_size=BATCH_SIZE,
    ):
        summary = temporal_batch_summary(
            batch.column("EventStartTimestamp").to_pandas()
        )
        total_records += summary["total"]
        valid_timestamps += summary["valid"]
        missing_timestamps += summary["missing"]
        year_counts.update(summary["year"])
        month_counts.update(summary["month"])
        weekday_counts.update(summary["weekday"])
        hour_counts.update(summary["hour"])
        daily_counts.update(summary["day"])
        if summary["minimum"] is not None:
            minimum_timestamp = (
                summary["minimum"]
                if minimum_timestamp is None
                else min(minimum_timestamp, summary["minimum"])
            )
            maximum_timestamp = (
                summary["maximum"]
                if maximum_timestamp is None
                else max(maximum_timestamp, summary["maximum"])
            )

    if total_records != EXPECTED_TOTAL_RECORDS:
        raise ValueError(f"Step 12 scanned {total_records:,} records.")
    if valid_timestamps != EXPECTED_TOTAL_RECORDS or missing_timestamps != 0:
        raise ValueError(
            f"Timestamp reconciliation failed: {valid_timestamps:,} valid, "
            f"{missing_timestamps:,} missing."
        )
    if len(daily_counts) != EXPECTED_OBSERVED_DATES:
        raise ValueError(
            f"Expected {EXPECTED_OBSERVED_DATES} observed dates; "
            f"found {len(daily_counts)}."
        )
    if sum(year_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Yearly event counts do not reconcile.")
    if sum(month_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Monthly event counts do not reconcile.")
    if sum(weekday_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Weekday event counts do not reconcile.")
    if sum(hour_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Hourly event counts do not reconcile.")
    if sum(daily_counts.values()) != EXPECTED_TOTAL_RECORDS:
        raise ValueError("Daily event counts do not reconcile.")

    weekday_order = (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    )
    quality_summary = pd.DataFrame(
        [
            {
                "total_records": total_records,
                "valid_start_timestamps": valid_timestamps,
                "missing_or_invalid_timestamps": missing_timestamps,
                "valid_percentage": 100 * valid_timestamps / total_records,
                "missing_percentage": 100 * missing_timestamps / total_records,
                "first_event": minimum_timestamp,
                "last_event": maximum_timestamp,
            }
        ]
    )
    year_summary = pd.DataFrame(
        sorted(year_counts.items()), columns=["year", "event_count"]
    )
    month_summary = pd.DataFrame(
        sorted(month_counts.items()), columns=["month", "event_count"]
    )
    weekday_summary = pd.DataFrame(
        {
            "weekday": weekday_order,
            "event_count": [weekday_counts[day] for day in weekday_order],
        }
    )
    hour_summary = pd.DataFrame(
        {
            "hour": range(24),
            "event_count": [hour_counts[hour] for hour in range(24)],
        }
    )
    daily_summary = pd.DataFrame(
        sorted(daily_counts.items()), columns=["date", "event_count"]
    )
    daily_summary["date"] = pd.to_datetime(daily_summary["date"])
    daily_summary["rolling_7_day_mean"] = (
        daily_summary["event_count"].rolling(window=7, min_periods=1).mean()
    )

    for name, summary in zip(
        TEMPORAL_TABLES,
        (
            quality_summary,
            year_summary,
            month_summary,
            weekday_summary,
            hour_summary,
            daily_summary,
        ),
    ):
        _write_csv(summary, TABLE_DIR / name)

    plt.style.use("seaborn-v0_8-whitegrid")
    plt.rcParams.update({"figure.dpi": 120, "savefig.dpi": 160})

    figure, axis = plt.subplots(figsize=(14, 6))
    axis.bar(month_summary["month"], month_summary["event_count"], color="#4C78A8")
    axis.set_title("Monthly Distribution of GSM Events")
    axis.set_xlabel("Month")
    axis.set_ylabel("Number of events")
    axis.tick_params(axis="x", rotation=90)
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, TEMPORAL_FIGURES[0])

    figure, axis = plt.subplots(figsize=(10, 5))
    axis.bar(weekday_summary["weekday"], weekday_summary["event_count"], color="#72B7B2")
    axis.set_title("GSM Events by Day of Week")
    axis.set_xlabel("Day of week")
    axis.set_ylabel("Number of events")
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, TEMPORAL_FIGURES[1])

    figure, axis = plt.subplots(figsize=(10, 5))
    axis.bar(hour_summary["hour"], hour_summary["event_count"], color="#F2CF5B")
    axis.set_title("GSM Events by Hour of Day")
    axis.set_xlabel("Hour of day")
    axis.set_ylabel("Number of events")
    axis.set_xticks(range(24))
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, TEMPORAL_FIGURES[2])

    figure, axis = plt.subplots(figsize=(15, 6))
    axis.plot(
        daily_summary["date"],
        daily_summary["event_count"],
        linewidth=0.7,
        alpha=0.5,
        label="Daily events",
    )
    axis.plot(
        daily_summary["date"],
        daily_summary["rolling_7_day_mean"],
        linewidth=1.8,
        color="#E45756",
        label="7-observed-date rolling mean",
    )
    axis.set_title("Daily GSM Event Counts Over Observed Dates")
    axis.set_xlabel("Observed date")
    axis.set_ylabel("Number of events")
    axis.ticklabel_format(axis="y", style="plain")
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, TEMPORAL_FIGURES[3])

    figure, axis = plt.subplots(figsize=(9, 5))
    axis.bar(
        year_summary["year"].astype(str),
        year_summary["event_count"],
        color="#B279A2",
    )
    axis.set_title("Yearly Distribution of GSM Events")
    axis.set_xlabel("Year")
    axis.set_ylabel("Number of events")
    axis.ticklabel_format(axis="y", style="plain")
    figure.tight_layout()
    _save_figure(figure, TEMPORAL_FIGURES[4])

    print("STEP 12: temporal event counts reconciled")
    print(quality_summary.to_string(index=False))
    print(f"Observed dates: {len(daily_summary)}")


def inventory_eda_artifacts():
    """Print an inventory of EDA figures and coordinate/temporal tables."""
    figures = sorted(FIGURE_DIR.glob("eda_*.png"))
    table_prefixes = ("coordinate_", "temporal_", "eda_")
    tables = sorted(
        path
        for path in TABLE_DIR.glob("*.csv")
        if path.name.startswith(table_prefixes)
    )
    print("\nSTEP 13: EDA artifact inventory")
    print(f"Figures: {len(figures)}")
    for path in figures:
        print(f"  {path.name}")
    print(f"Tables: {len(tables)}")
    for path in tables:
        print(f"  {path.name}")
    for path in (PROJECT_DIR / "docs" / "REPORT.md", PROJECT_DIR / "docs" / "decisions.md"):
        print(f"{'Present' if path.is_file() else 'Missing'}: {path.name}")
    return len(figures), len(tables)


def main():
    if not CLEANED_DIR.is_dir():
        raise FileNotFoundError(f"Cleaned Parquet directory not found: {CLEANED_DIR}")
    if _validate_existing_outputs():
        print("Existing Step 11-12 outputs are complete and validated; no files were rewritten.")
        inventory_eda_artifacts()
        return
    dataset = ds.dataset(CLEANED_DIR, format="parquet")
    required_columns = {
        "EventDescription",
        "start_coordinate_valid",
        "end_coordinate_valid",
        "start_coordinate_malformed",
        "end_coordinate_malformed",
        "start_coordinate_out_of_range",
        "end_coordinate_out_of_range",
        "StartLongitude",
        "StartLatitude",
        "EndLongitude",
        "EndLatitude",
        "EventStartTimestamp",
    }
    missing_columns = required_columns.difference(dataset.schema.names)
    if missing_columns:
        raise ValueError(
            "Cleaned dataset is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    _check_output_paths()
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    run_step_11(dataset)
    run_step_12(dataset)
    inventory_eda_artifacts()


if __name__ == "__main__":
    main()
