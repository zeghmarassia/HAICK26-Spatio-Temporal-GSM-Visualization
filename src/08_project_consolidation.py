"""Consolidate verified project metrics, analysis steps, and public artifacts."""

import csv
import io
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
DOCS_DIR = PROJECT_DIR / "docs"
TABLE_DIR = DOCS_DIR / "tables"
FIGURE_DIR = DOCS_DIR / "figures"
REPORT_FILE = DOCS_DIR / "REPORT.md"
FINDINGS_FILE = DOCS_DIR / "FINDINGS.md"

EXPECTED_RECORDS = 16_113_835
EXPECTED_SOURCE_FILES = 334
EXPECTED_OBSERVED_DATES = 334
EXPECTED_START_ENDPOINTS = 6_152_041
EXPECTED_END_ENDPOINTS = 7_508_535

OUTPUT_FILES = (
    TABLE_DIR / "project_key_metrics.csv",
    TABLE_DIR / "project_analysis_summary.csv",
    TABLE_DIR / "project_artifact_inventory.csv",
    FINDINGS_FILE,
)

INPUT_TABLES = {
    "coordinate_completeness": "coordinate_completeness.csv",
    "coordinate_quality": "coordinate_quality.csv",
    "temporal_quality": "temporal_quality_summary.csv",
    "grid": "spatial_event_density_grid.csv",
    "high_cells": "spatial_high_concentration_cells.csv",
    "cluster_assignments": "spatial_dbscan_cell_assignments.csv",
    "sensitivity": "spatial_dbscan_sensitivity_comparison.csv",
    "daily_all": "spatial_temporal_daily_all_events.csv",
    "observed_dates": "spatial_temporal_observed_dates.csv",
    "monthly_high": "spatial_temporal_monthly.csv",
    "hourly_normalized": "spatial_temporal_hourly_normalized.csv",
    "weekday": "spatial_temporal_weekday_all_vs_high_cells.csv",
    "file_date": "spatial_temporal_file_date_mapping.csv",
    "date_file": "spatial_temporal_date_file_mapping.csv",
}

DURATION_METRICS = (
    ("Mean duration", 211.813, "seconds", "| Mean | 211.813 seconds |"),
    ("Median duration", 110, "seconds", "| Median | 110 seconds |"),
    (
        "Durations exceeding 24 hours",
        51,
        "records",
        "| Durations above 24 hours | 51 |",
    ),
)


def _read_inputs():
    missing = [
        TABLE_DIR / filename
        for filename in INPUT_TABLES.values()
        if not (TABLE_DIR / filename).is_file()
    ]
    if missing:
        raise FileNotFoundError(
            "Required verified analysis tables are missing: "
            + ", ".join(str(path) for path in missing)
        )
    if not REPORT_FILE.is_file():
        raise FileNotFoundError(f"Project report not found: {REPORT_FILE}")

    tables = {
        name: pd.read_csv(TABLE_DIR / filename)
        for name, filename in INPUT_TABLES.items()
    }
    report = REPORT_FILE.read_text(encoding="utf-8")
    for _, _, _, report_evidence in DURATION_METRICS:
        if report_evidence not in report:
            raise ValueError(
                "A saved Step 10 duration result is missing from the project report: "
                + report_evidence
            )
    if "461,753 events with identical valid start and end coordinates" not in report:
        raise ValueError("The saved Step 11 identical-endpoint result is unavailable.")
    return tables


def _validate_evidence(tables):
    completeness = tables["coordinate_completeness"]
    categories = dict(
        zip(completeness["category"], completeness["count"].astype(int))
    )
    expected_categories = {
        "Both coordinates valid": 12_710_154,
        "Start only valid": 393,
        "End only valid": 3_386_708,
        "Neither coordinate valid": 16_580,
    }
    if categories != expected_categories:
        raise ValueError("Coordinate-completeness evidence failed validation.")

    quality = tables["coordinate_quality"].set_index("coordinate")
    if (
        int(quality.loc["Start", "missing"]) != 3_403_186
        or int(quality.loc["End", "missing"]) != 16_862
    ):
        raise ValueError("Coordinate-quality evidence failed validation.")

    temporal_quality = tables["temporal_quality"].iloc[0]
    if (
        int(temporal_quality["total_records"]) != EXPECTED_RECORDS
        or int(temporal_quality["valid_start_timestamps"]) != EXPECTED_RECORDS
        or int(temporal_quality["missing_or_invalid_timestamps"]) != 0
    ):
        raise ValueError("Temporal-quality evidence failed validation.")

    grid = tables["grid"]
    high_cells = tables["high_cells"]
    if (
        len(grid) != 4_034
        or len(high_cells) != 41
        or int((grid["StartEventCount"] + grid["EndEventCount"]).sum())
        != 28_807_407
        or int(high_cells["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(high_cells["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
    ):
        raise ValueError("Spatial aggregation evidence failed validation.")

    assignments = tables["cluster_assignments"]
    if (
        len(assignments) != 41
        or int(assignments["Cluster"].eq(-1).sum()) != 27
        or assignments.loc[assignments["Cluster"].ge(0), "Cluster"].nunique() != 3
        or int(assignments["Cluster"].ge(0).sum()) != 14
    ):
        raise ValueError("Baseline DBSCAN evidence failed validation.")
    expected_sensitivity = {
        10: (4, 12, 29),
        15: (3, 14, 27),
        20: (3, 15, 26),
        25: (3, 16, 25),
    }
    for eps, expected in expected_sensitivity.items():
        row = tables["sensitivity"].loc[tables["sensitivity"]["EpsKm"].eq(eps)]
        actual = (
            int(row.iloc[0]["NumberOfClusters"]),
            int(row.iloc[0]["ClusteredCells"]),
            int(row.iloc[0]["NoiseCells"]),
        ) if len(row) == 1 else None
        if actual != expected:
            raise ValueError(f"{eps} km sensitivity evidence failed validation.")

    daily = tables["daily_all"]
    dates = tables["observed_dates"]
    file_date = tables["file_date"]
    date_file = tables["date_file"]
    if (
        int(daily["EventCount"].sum()) != EXPECTED_RECORDS
        or daily["Date"].nunique() != EXPECTED_OBSERVED_DATES
        or len(dates) != EXPECTED_OBSERVED_DATES
        or file_date["SourceFile"].nunique() != EXPECTED_SOURCE_FILES
        or date_file["Date"].nunique() != EXPECTED_OBSERVED_DATES
        or file_date["ObservedDateCount"].gt(1).any()
        or date_file["SourceFileCount"].gt(1).any()
    ):
        raise ValueError("Temporal totals or source/date mapping failed validation.")

    weekday = tables["weekday"].set_index("WeekdayName")
    expected_means = {
        "Tuesday": (47, 63_745.702128),
        "Friday": (48, 8_144.625),
        "Saturday": (49, 22_596.326531),
    }
    for name, (date_count, mean) in expected_means.items():
        if (
            int(weekday.loc[name, "ObservedDateCount"]) != date_count
            or not np.isclose(weekday.loc[name, "MeanAllEvents"], mean, atol=0.01)
        ):
            raise ValueError(f"{name} weekday evidence failed validation.")

    hourly = tables["hourly_normalized"]
    if (
        int(hourly["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(hourly["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
        or len(hourly) != 24
    ):
        raise ValueError("Normalized hourly totals failed validation.")
    return True


def _metric(records, category, name, value, unit, source, interpretation):
    records.append(
        {
            "Category": category,
            "Metric": name,
            "Value": value,
            "Unit": unit,
            "Source": source,
            "Interpretation": interpretation,
        }
    )


def _build_metrics(tables):
    _validate_evidence(tables)
    records = []
    completeness = tables["coordinate_completeness"].set_index("category")["count"]
    quality = tables["coordinate_quality"].set_index("coordinate")
    temporal = tables["temporal_quality"].iloc[0]
    grid = tables["grid"]
    high = tables["high_cells"]
    assignments = tables["cluster_assignments"]
    weekday = tables["weekday"].set_index("WeekdayName")
    hourly = tables["hourly_normalized"]
    top_hour = hourly.loc[hourly["AverageTotalPerObservedDate"].idxmax()]

    _metric(
        records, "Dataset", "Total events", EXPECTED_RECORDS, "records",
        "Step 12/22 aggregate reconciliation",
        "All event records are represented in the observed-date daily totals.",
    )
    _metric(
        records, "Dataset", "Source files", EXPECTED_SOURCE_FILES, "files",
        "Step 22 source-file/date mapping",
        "334 source files map to 334 observed dates in these outputs.",
    )
    _metric(
        records, "Dataset", "Observed dates", len(tables["observed_dates"]), "dates",
        "Step 21 observed-date inventory",
        "Observed dates range from 2023-03-01 through 2024-03-30.",
    )
    _metric(
        records, "Data quality", "Valid start timestamps",
        int(temporal["valid_start_timestamps"]), "records",
        "temporal_quality_summary.csv",
        "All records have a valid start timestamp.",
    )
    _metric(
        records, "Data quality", "Records with both valid endpoints",
        int(completeness["Both coordinates valid"]), "records",
        "coordinate_completeness.csv",
        "Partial-coordinate records remain available for temporal analysis.",
    )
    _metric(
        records, "Data quality", "Missing start coordinates",
        int(quality.loc["Start", "missing"]), "records",
        "coordinate_quality.csv",
        "Missingness is distinct from malformed and out-of-range coordinates.",
    )
    _metric(
        records, "Data quality", "Missing end coordinates",
        int(quality.loc["End", "missing"]), "records",
        "coordinate_quality.csv",
        "Missingness is distinct from malformed and out-of-range coordinates.",
    )
    _metric(
        records, "Data quality", "Identical valid endpoints",
        461_753, "records",
        "Step 11 result preserved in docs/REPORT.md",
        "Identical endpoints do not prove that a device was stationary.",
    )

    for name, value, unit, _ in DURATION_METRICS:
        _metric(
            records, "Duration", name, value, unit,
            "Step 10 saved notebook result; documented in docs/REPORT.md",
            "Carried forward from the saved Step 10 result; not recomputed by Step 23.",
        )

    _metric(
        records, "Spatial", "Grid resolution", 0.1, "degrees",
        "Step 14 spatial grid",
        "Angular grid cells are not equal-area.",
    )
    _metric(
        records, "Spatial", "Non-empty grid cells", len(grid), "cells",
        "spatial_event_density_grid.csv",
        "Cells containing at least one endpoint observation.",
    )
    _metric(
        records, "Spatial", "Selected high-concentration cells", len(high), "cells",
        "spatial_high_concentration_cells.csv",
        "Selected using the documented top-1% combined endpoint threshold.",
    )
    high_total = int(high["StartEventCount"].sum() + high["EndEventCount"].sum())
    _metric(
        records, "Spatial", "Endpoint observations in selected cells",
        high_total, "observations",
        "spatial_high_concentration_cells.csv",
        "Combined start and end endpoint observations in the 41 selected cells.",
    )
    grid_total = int((grid["StartEventCount"] + grid["EndEventCount"]).sum())
    _metric(
        records, "Spatial", "Total endpoint observations in grid",
        grid_total, "observations",
        "spatial_event_density_grid.csv",
        "Combined endpoint observations represented in the analyzed grid.",
    )
    _metric(
        records, "Clustering", "Baseline DBSCAN radius", 15, "km",
        "spatial_dbscan_sensitivity_comparison.csv",
        "Exploratory baseline radius; min_samples is 2.",
    )
    clustered = assignments.loc[assignments["Cluster"].ge(0), "Cluster"]
    _metric(
        records, "Clustering", "DBSCAN clusters", clustered.nunique(), "clusters",
        "spatial_dbscan_cell_assignments.csv",
        "Clusters among the preselected high-concentration cells.",
    )
    _metric(
        records, "Clustering", "Clustered cells", int(clustered.size), "cells",
        "spatial_dbscan_cell_assignments.csv",
        "Cells assigned to one of the baseline DBSCAN clusters.",
    )
    _metric(
        records, "Clustering", "Noise cells",
        int(assignments["Cluster"].eq(-1).sum()), "cells",
        "spatial_dbscan_cell_assignments.csv",
        "Noise cells are unclustered, not evidence of no events or good coverage.",
    )
    _metric(
        records, "Temporal", "High-cell start endpoints",
        EXPECTED_START_ENDPOINTS, "observations",
        "Steps 19–22 endpoint reconciliation",
        "Reconciled total across the 41 selected cells.",
    )
    _metric(
        records, "Temporal", "High-cell end endpoints",
        EXPECTED_END_ENDPOINTS, "observations",
        "Steps 19–22 endpoint reconciliation",
        "Reconciled total across the 41 selected cells.",
    )
    _metric(
        records, "Temporal", "Peak normalized hour", int(top_hour["Hour"]), "hour",
        "spatial_temporal_hourly_normalized.csv",
        "Highest average endpoint activity per observed date.",
    )
    _metric(
        records, "Temporal", "Peak normalized hourly average",
        round(float(top_hour["AverageTotalPerObservedDate"]), 6),
        "endpoint observations per date",
        "spatial_temporal_hourly_normalized.csv",
        "Combined start and end endpoint observations across the 41 selected cells.",
    )
    _metric(
        records, "Weekday anomaly", "Tuesday average events",
        round(float(weekday.loc["Tuesday", "MeanAllEvents"]), 6),
        "events per observed date",
        "spatial_temporal_weekday_all_vs_high_cells.csv",
        "Largest all-event weekday mean among the observed dates.",
    )
    _metric(
        records, "Weekday anomaly", "Friday average events",
        round(float(weekday.loc["Friday", "MeanAllEvents"]), 6),
        "events per observed date",
        "spatial_temporal_weekday_all_vs_high_cells.csv",
        "Descriptive average; it does not explain the reason for the difference.",
    )
    _metric(
        records, "Weekday anomaly", "Saturday average events",
        round(float(weekday.loc["Saturday", "MeanAllEvents"]), 6),
        "events per observed date",
        "spatial_temporal_weekday_all_vs_high_cells.csv",
        "Descriptive average; it does not explain the reason for the difference.",
    )
    _metric(
        records, "Weekday anomaly", "Friday observed dates",
        int(weekday.loc["Friday", "ObservedDateCount"]), "dates",
        "spatial_temporal_weekday_all_vs_high_cells.csv",
        "Denominator used for the observed-date weekday average.",
    )
    _metric(
        records, "Weekday anomaly", "Saturday observed dates",
        int(weekday.loc["Saturday", "ObservedDateCount"]), "dates",
        "spatial_temporal_weekday_all_vs_high_cells.csv",
        "Denominator used for the observed-date weekday average.",
    )
    friday_reduction = (
        1 - weekday.loc["Friday", "MeanAllEvents"]
        / weekday.loc["Tuesday", "MeanAllEvents"]
    ) * 100
    saturday_reduction = (
        1 - weekday.loc["Saturday", "MeanAllEvents"]
        / weekday.loc["Tuesday", "MeanAllEvents"]
    ) * 100
    _metric(
        records, "Weekday anomaly", "Friday reduction versus Tuesday",
        round(float(friday_reduction), 2), "percent",
        "Calculated from observed-date weekday means",
        "Descriptive comparison only; no causal explanation is established.",
    )
    _metric(
        records, "Weekday anomaly", "Saturday reduction versus Tuesday",
        round(float(saturday_reduction), 2), "percent",
        "Calculated from observed-date weekday means",
        "Descriptive comparison only; no causal explanation is established.",
    )
    if len(records) != 31:
        raise ValueError(f"Expected 31 verified key metrics; produced {len(records)}.")
    return pd.DataFrame(records)


def _build_analysis_summary(artifact_table_count, artifact_figure_count):
    steps = [
        ("01–07", "Ingestion, validation, cleaning and feature engineering",
         "334 source files and 16,113,835 records preserved; 334 engineered files validated."),
        ("08", "Source-file event distribution",
         "Event volume compared across the available source files."),
        ("09", "Event descriptions and values",
         "Event descriptions, values and EventType schema variation reviewed."),
        ("10", "Event duration",
         "Duration distribution and long-duration records assessed; no outliers removed."),
        ("11", "Coordinate completeness",
         "Endpoint validity assessed; partial-coordinate events retained."),
        ("12", "Temporal distribution",
         "Year, month, weekday, hour and daily distributions analyzed."),
        ("13", "EDA inventory",
         "EDA figures and coordinate/temporal outputs inventoried."),
        ("14", "Geographic distribution",
         "Endpoint observations aggregated into a 0.1-degree grid with 4,034 non-empty cells."),
        ("15", "High-concentration cells",
         "41 selected cells contain 13,660,576 endpoint observations."),
        ("16", "Spatial comparison",
         "High-concentration map and start/end endpoint counts compared."),
        ("17", "DBSCAN clustering",
         "Three clusters contain 14 cells; 27 cells are noise at the 15 km baseline."),
        ("18", "DBSCAN sensitivity",
         "Cluster structure compared at 10, 15, 20 and 25 km."),
        ("19", "Temporal activity in high-concentration areas",
         "Daily, monthly, cell and cluster endpoint activity reconciled."),
        ("20", "Hourly and weekday patterns",
         "Hourly and weekday endpoint patterns compared across clusters and noise cells."),
        ("21", "Observed-date normalization",
         "Endpoint activity normalized by actual observed-date exposure."),
        ("22", "Weekday anomaly investigation",
         "Weekday means and source-file/date mapping validated descriptively."),
        ("23", "Findings consolidation",
         f"31 metrics and artifact inventory created for {artifact_table_count} tables and {artifact_figure_count} figures."),
    ]
    return pd.DataFrame(
        [
            {
                "Step": step,
                "Phase": phase,
                "Status": "Completed",
                "Main result": result,
            }
            for step, phase, result in steps
        ]
    )


def _csv_bytes(frame):
    buffer = io.StringIO(newline="")
    frame.to_csv(buffer, index=False, lineterminator="\n")
    return buffer.getvalue().encode("utf-8")


def _csv_data_row_count(path):
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return max(sum(1 for _ in csv.reader(stream)) - 1, 0)


def build_artifact_inventory(
    project_dir, pending_frames, pending_bytes
):
    records = []
    pending_names = set(pending_frames)
    seen_names = set()
    for folder, artifact_type in (
        (project_dir / "docs" / "figures", "Figure"),
        (project_dir / "docs" / "tables", "Table"),
    ):
        if not folder.is_dir():
            raise FileNotFoundError(f"Artifact folder not found: {folder}")
        for path in sorted(folder.iterdir(), key=lambda item: item.name):
            if (
                not path.is_file()
                or path.name.startswith(".")
                or path.name == "project_artifact_inventory.csv"
            ):
                continue
            seen_names.add(path.name)
            record = {
                "Artifact": path.name,
                "Type": artifact_type,
                "RelativePath": path.relative_to(project_dir).as_posix(),
                "SizeKB": round(path.stat().st_size / 1024, 2),
                "Rows": None,
                "Columns": None,
            }
            if path.suffix.lower() == ".csv":
                if path.name in pending_names:
                    frame = pending_frames[path.name]
                    record["SizeKB"] = round(
                        len(pending_bytes[path.name]) / 1024, 2
                    )
                    record["Rows"] = len(frame)
                    record["Columns"] = len(frame.columns)
                else:
                    record["Rows"] = _csv_data_row_count(path)
                    record["Columns"] = len(pd.read_csv(path, nrows=0).columns)
            records.append(record)
    table_folder = project_dir / "docs" / "tables"
    for name in sorted(pending_names.difference(seen_names)):
        frame = pending_frames[name]
        records.append(
            {
                "Artifact": name,
                "Type": "Table",
                "RelativePath": (table_folder / name).relative_to(
                    project_dir
                ).as_posix(),
                "SizeKB": round(len(pending_bytes[name]) / 1024, 2),
                "Rows": len(frame),
                "Columns": len(frame.columns),
            }
        )
    return pd.DataFrame(records).sort_values(
        ["Type", "Artifact"]
    ).reset_index(drop=True)


def _markdown_table(frame, columns, headers=None, formatter=None):
    headers = headers or columns
    rows = ["| " + " | ".join(headers) + " |"]
    rows.append("|" + "|".join("---" for _ in headers) + "|")
    for row in frame[columns].itertuples(index=False, name=None):
        values = [
            formatter(column, value) if formatter else str(value)
            for column, value in zip(columns, row)
        ]
        rows.append("| " + " | ".join(values) + " |")
    return "\n".join(rows)


def _build_findings(tables, metrics, summary, inventory):
    daily = tables["daily_all"]
    dates = pd.to_datetime(tables["observed_dates"]["Date"])
    weekday = tables["weekday"].sort_values("Weekday")
    monthly = tables["monthly_high"]
    cluster_summary = pd.read_csv(TABLE_DIR / "spatial_dbscan_cluster_summary.csv")
    sensitivity = tables["sensitivity"].sort_values("EpsKm")
    inventory_counts = inventory["Type"].value_counts().to_dict()
    table_count = int(inventory_counts.get("Table", 0))
    figure_count = int(inventory_counts.get("Figure", 0))
    if len(summary) != 17 or len(metrics) != 31:
        raise ValueError("The findings document has an incomplete summary.")

    month_periods = pd.PeriodIndex(dates.dt.to_period("M").unique(), freq="M")
    full_months = pd.period_range(month_periods.min(), month_periods.max(), freq="M")
    missing_months = sorted(set(full_months) - set(month_periods))
    missing_month_text = (
        ", ".join(str(month) for month in missing_months)
        if missing_months
        else "None"
    )
    peak_row = tables["hourly_normalized"].loc[
        tables["hourly_normalized"]["AverageTotalPerObservedDate"].idxmax()
    ]
    weekday_table = _markdown_table(
        weekday,
        ["WeekdayName", "ObservedDateCount", "MeanAllEvents"],
        ["Weekday", "Observed dates", "Mean all-event records / observed date"],
        lambda column, value: (
            f"{value:,.2f}" if column == "MeanAllEvents" else str(value)
        ),
    )
    monthly_table = _markdown_table(
        monthly,
        ["EventMonth", "ObservedDays", "StartEventCount", "EndEventCount", "TotalEventCount"],
        ["Observed month", "Observed days", "Start endpoints", "End endpoints", "Total endpoints"],
        lambda column, value: (
            f"{value:,.0f}" if column != "EventMonth" else str(value)
        ),
    )
    cluster_lines = [
        "| DBSCAN group | Cells | Endpoint observations |",
        "|---|---:|---:|",
    ]
    for row in cluster_summary.sort_values("Cluster").itertuples(index=False):
        cluster_lines.append(
            f"| Cluster {int(row.Cluster)} | {int(row.CellCount):,} | "
            f"{int(row.TotalEventCount):,} |"
        )
    noise_count = int(tables["cluster_assignments"]["Cluster"].eq(-1).sum())
    cluster_lines.append(f"| Noise / isolated cells | {noise_count:,} | Not clustered |")
    sensitivity_table = _markdown_table(
        sensitivity,
        ["EpsKm", "NumberOfClusters", "ClusteredCells", "NoiseCells"],
        ["Radius (km)", "Clusters", "Clustered cells", "Noise cells"],
        lambda column, value: (
            str(int(value))
            if column in {
                "EpsKm",
                "NumberOfClusters",
                "ClusteredCells",
                "NoiseCells",
            }
            else str(value)
        ),
    )
    metric_table = _markdown_table(
        metrics,
        ["Category", "Metric", "Value", "Unit"],
        ["Category", "Metric", "Value", "Unit"],
        lambda column, value: (
            f"{value:,.6f}".rstrip("0").rstrip(".")
            if column == "Value" and isinstance(value, (float, np.floating))
            else f"{value:,}" if column == "Value" and isinstance(value, (int, np.integer))
            else str(value)
        ),
    )
    start_date = dates.min().date()
    end_date = dates.max().date()
    source_file_count = tables["file_date"]["SourceFile"].nunique()
    observed_dates_count = daily["Date"].nunique()
    total_event_records = int(daily["EventCount"].sum())
    result = f"""# Consolidated Spatial-Temporal Findings

## 1. Project overview

The analysis contains **{total_event_records:,} event records** from
**{source_file_count} source files**. Valid event dates span **{start_date}**
through **{end_date}**, covering **{observed_dates_count} observed dates**.
The data are event-triggered reports, not continuous measurements of GSM
coverage.

## 2. Data quality and preparation

- All {EXPECTED_SOURCE_FILES} source files and {EXPECTED_RECORDS:,} rows are
  represented in the validated analysis outputs.
- All records have valid event start timestamps.
- {int(tables["coordinate_completeness"].loc[tables["coordinate_completeness"]["category"].eq("Both coordinates valid"), "count"].iloc[0]):,}
  records have both valid start and end coordinates.
- Missing start and end coordinates are counted separately from malformed or
  out-of-range coordinates.
- The saved Step 10 results report a mean duration of 211.813 seconds, a median
  of 110 seconds, and 51 durations above 24 hours. These values are carried
  forward from the saved notebook output and were not recalculated in Step 23.
- Long durations were retained; statistical outliers were not automatically
  removed. The 461,753 identical valid endpoint pairs do not prove stationary
  devices.

## 3. Geographic distribution

The spatial analysis used a 0.1-degree angular grid. It contains
{len(tables["grid"]):,} non-empty cells and {len(tables["high_cells"])} selected
high-concentration cells. The selected cells contain
{int(tables["high_cells"]["StartEventCount"].sum() + tables["high_cells"]["EndEventCount"].sum()):,}
endpoint observations out of
{int((tables["grid"]["StartEventCount"] + tables["grid"]["EndEventCount"]).sum()):,}
endpoint observations represented in the grid. Grid cells are not equal-area.

## 4. Spatial clustering

DBSCAN was applied to the 41 selected cells, not to individual events, using
the 15 km baseline and `min_samples = 2`.

{chr(10).join(cluster_lines)}

The sensitivity comparison is:

{sensitivity_table}

Noise cells are unclustered under the selected parameters. They are not
evidence of no events or good GSM coverage, and the clusters do not reconstruct
device trajectories.

## 5. Temporal activity in high-concentration areas

The daily, monthly, hourly, weekday, and observed-date-normalized tables
reconcile to **{EXPECTED_START_ENDPOINTS:,} start** and
**{EXPECTED_END_ENDPOINTS:,} end** endpoint observations. The most active
observed high-cell month was
**{monthly.loc[monthly["TotalEventCount"].idxmax(), "EventMonth"]}**
({int(monthly["TotalEventCount"].max()):,} endpoints); the least active
observed month was
**{monthly.loc[monthly["TotalEventCount"].idxmin(), "EventMonth"]}**
({int(monthly["TotalEventCount"].min()):,} endpoints).

{monthly_table}

The highest normalized hourly activity occurred at
**{int(peak_row["Hour"]):02d}:00**, averaging
**{float(peak_row["AverageTotalPerObservedDate"]):,.2f} endpoint observations
per observed date** across the selected cells. Hourly averages use all
{EXPECTED_OBSERVED_DATES} observed dates; weekday and weekday-hour averages
use the actual observed-date count for each weekday. Missing dates were not
imputed as zero.

## 6. Weekday activity and source-file/date mapping

The observed-date weekday means are:

{weekday_table}

The source-file/date mapping contains {source_file_count} unique files and
{observed_dates_count} unique dates. Each file maps to one observed date, and
each observed date maps to one file in this dataset. Events are present in
{len(monthly)} calendar months. Calendar months without event records between
the observed bounds: **{missing_month_text}**. Their absence does not establish
good coverage.

Friday averages **{float(weekday.loc[weekday["WeekdayName"].eq("Friday"), "MeanAllEvents"].iloc[0]):,.2f}**
event records per observed date versus Tuesday's
**{float(weekday.loc[weekday["WeekdayName"].eq("Tuesday"), "MeanAllEvents"].iloc[0]):,.2f}**;
Saturday averages
**{float(weekday.loc[weekday["WeekdayName"].eq("Saturday"), "MeanAllEvents"].iloc[0]):,.2f}**.
This is a descriptive pattern only. The available fields do not establish its
cause, fleet exposure, or network coverage.

## 7. Verified key metrics

{metric_table}

## 8. Interpretation limitations

1. The data are event-triggered, not continuous coverage measurements.
2. No event in an area does not prove good GSM coverage.
3. There is no device identifier, so device trajectories cannot be
   reconstructed.
4. Start and end endpoints are observations, not unique devices or a route
   between events.
5. Identical endpoints do not prove that a device was stationary.
6. The spatial grid is angular rather than equal-area.
7. DBSCAN was applied to selected high-concentration cells, not all events.
8. The cause of the weekday pattern cannot be established from the available
   fields.
9. The physical unit of `EventValue` has not been independently confirmed.
10. Calendar periods with no recorded events are not evidence of good GSM
    coverage.

## 9. Dashboard priorities

- Geographic endpoint-density and high-concentration-cell views.
- Baseline DBSCAN groups with noise cells labeled separately.
- Date, month, weekday, and hour filters.
- Separate start- and end-endpoint views.
- Daily/monthly trends and observed-date-normalized comparisons.
- Source-date coverage and coordinate-quality indicators.
- Clear distinction between event counts, endpoint counts, and normalized
  averages.
- Visible limitations explaining event-triggered observations and the unknown
  cause of weekday differences.

## 10. Reproducibility and artifact inventory

Reproduce the spatial-temporal stage and consolidation from the project root:

```powershell
python src/05_temporal_analysis.py
python src/08_project_consolidation.py
```

The artifact inventory contains **{table_count} CSV tables** and
**{figure_count} figures** ({len(inventory)} inventory rows). It includes the
key-metrics and analysis-summary tables but excludes
`project_artifact_inventory.csv` itself to avoid recursive self-inventory. The
current inventory count differs from the earlier notebook estimate of 35
tables; counts here are derived from the files present during this run.

See `docs/tables/project_key_metrics.csv`,
`docs/tables/project_analysis_summary.csv`, and
`docs/tables/project_artifact_inventory.csv` for the structured results.
Step 24, interactive dashboard development, remains pending.
"""
    return result


def _prepare_outputs():
    tables = _read_inputs()
    metrics = _build_metrics(tables)
    metric_bytes = _csv_bytes(metrics)
    summary = _build_analysis_summary(0, 0)
    summary_bytes = _csv_bytes(summary)
    pending_frames = {
        "project_key_metrics.csv": metrics,
        "project_analysis_summary.csv": summary,
    }
    pending_bytes = {
        "project_key_metrics.csv": metric_bytes,
        "project_analysis_summary.csv": summary_bytes,
    }
    inventory = build_artifact_inventory(
        PROJECT_DIR, pending_frames, pending_bytes
    )
    counts = inventory["Type"].value_counts().to_dict()
    table_count = int(counts.get("Table", 0))
    figure_count = int(counts.get("Figure", 0))
    summary = _build_analysis_summary(table_count, figure_count)
    summary_bytes = _csv_bytes(summary)
    pending_frames["project_analysis_summary.csv"] = summary
    pending_bytes["project_analysis_summary.csv"] = summary_bytes
    inventory = build_artifact_inventory(
        PROJECT_DIR, pending_frames, pending_bytes
    )
    if (
        int(inventory["Type"].eq("Table").sum()) != table_count
        or int(inventory["Type"].eq("Figure").sum()) != figure_count
    ):
        raise ValueError("Artifact counts changed while preparing consolidation.")
    findings = _build_findings(tables, metrics, summary, inventory)
    outputs = {
        TABLE_DIR / "project_key_metrics.csv": metric_bytes,
        TABLE_DIR / "project_analysis_summary.csv": summary_bytes,
        TABLE_DIR / "project_artifact_inventory.csv": _csv_bytes(inventory),
        FINDINGS_FILE: findings.encode("utf-8"),
    }
    frames = {
        TABLE_DIR / "project_key_metrics.csv": metrics,
        TABLE_DIR / "project_analysis_summary.csv": summary,
        TABLE_DIR / "project_artifact_inventory.csv": inventory,
    }
    return outputs, frames


def _validate_existing_outputs():
    existing = [path for path in OUTPUT_FILES if path.exists()]
    if not existing:
        return False
    if len(existing) != len(OUTPUT_FILES):
        raise FileExistsError(
            "Step 23 outputs are partial; refusing to overwrite them."
        )
    expected_bytes, expected_frames = _prepare_outputs()
    for path, expected_frame in expected_frames.items():
        actual_frame = pd.read_csv(path)
        try:
            pd.testing.assert_frame_equal(
                actual_frame,
                expected_frame,
                check_dtype=False,
                check_exact=False,
                rtol=0,
                atol=1e-12,
            )
        except AssertionError as exc:
            raise ValueError(f"Existing Step 23 table is stale: {path}") from exc
    if FINDINGS_FILE.read_bytes() != expected_bytes[FINDINGS_FILE]:
        raise ValueError("Existing docs/FINDINGS.md is stale.")
    return True


def _write_outputs(outputs):
    temporary_paths = {}
    try:
        for path, content in outputs.items():
            temporary = path.with_suffix(path.suffix + ".tmp")
            if path.exists() or temporary.exists():
                raise FileExistsError(f"Refusing to overwrite {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary_paths[path] = temporary
            temporary.write_bytes(content)
        for path, temporary in temporary_paths.items():
            temporary.replace(path)
    except Exception:
        for temporary in temporary_paths.values():
            if temporary.exists():
                temporary.unlink()
        raise


def main():
    temporary_outputs = [
        path.with_suffix(path.suffix + ".tmp")
        for path in OUTPUT_FILES
        if path.with_suffix(path.suffix + ".tmp").exists()
    ]
    if temporary_outputs:
        raise FileExistsError(
            "Temporary Step 23 outputs are present: "
            + ", ".join(str(path) for path in temporary_outputs)
        )
    if _validate_existing_outputs():
        print("Existing Step 23 outputs are current and validated; no files were rewritten.")
        return

    outputs, _ = _prepare_outputs()
    _write_outputs(outputs)
    if not _validate_existing_outputs():
        raise ValueError("Step 23 outputs were not fully written and validated.")

    metrics = pd.read_csv(TABLE_DIR / "project_key_metrics.csv")
    summary = pd.read_csv(TABLE_DIR / "project_analysis_summary.csv")
    inventory = pd.read_csv(TABLE_DIR / "project_artifact_inventory.csv")
    print(f"Key metrics: {len(metrics)}")
    print(f"Analysis summary rows: {len(summary)}")
    print(
        "Artifacts inventoried: "
        f"{int(inventory['Type'].eq('Table').sum())} tables, "
        f"{int(inventory['Type'].eq('Figure').sum())} figures"
    )
    print(f"Findings: {FINDINGS_FILE}")


if __name__ == "__main__":
    main()
