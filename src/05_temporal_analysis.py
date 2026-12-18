"""Generate spatial-temporal endpoint and weekday analyses in bounded batches."""

from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq


PROJECT_DIR = Path(__file__).resolve().parents[1]
ENGINEERED_DIR = PROJECT_DIR / "data" / "processed" / "engineered_parquet"
TABLE_DIR = PROJECT_DIR / "docs" / "tables"
FIGURE_DIR = PROJECT_DIR / "docs" / "figures"
HIGH_CELLS_FILE = TABLE_DIR / "spatial_high_concentration_cells.csv"
CLUSTER_FILE = TABLE_DIR / "spatial_dbscan_sensitivity_assignments.csv"

GRID_SIZE = 0.1
BATCH_SIZE = 100_000
EARTH_GRID_LON_MIN, EARTH_GRID_LON_MAX = -8.5, 38.3
EARTH_GRID_LAT_MIN, EARTH_GRID_LAT_MAX = -6.7, 38.4
LON_EDGES = np.arange(
    EARTH_GRID_LON_MIN, EARTH_GRID_LON_MAX + GRID_SIZE, GRID_SIZE
)
LAT_EDGES = np.arange(
    EARTH_GRID_LAT_MIN, EARTH_GRID_LAT_MAX + GRID_SIZE, GRID_SIZE
)
WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

EXPECTED_FILE_COUNT = 334
EXPECTED_TOTAL_ROWS = 16_113_835
EXPECTED_START_ENDPOINTS = 6_152_041
EXPECTED_END_ENDPOINTS = 7_508_535
EXPECTED_OBSERVED_DATES = 334
EXPECTED_WEEKDAY_MEANS = {
    1: 63_745.702128,
    4: 8_144.625,
    5: 22_596.326531,
}

TABLE_FILES = (
    "spatial_temporal_daily.csv",
    "spatial_temporal_monthly.csv",
    "spatial_temporal_cell_daily.csv",
    "spatial_temporal_cluster_daily.csv",
    "spatial_temporal_cluster_monthly.csv",
    "spatial_temporal_hourly.csv",
    "spatial_temporal_weekday.csv",
    "spatial_temporal_hourly_by_cluster.csv",
    "spatial_temporal_weekday_by_cluster.csv",
    "spatial_temporal_observed_dates.csv",
    "spatial_temporal_observed_dates_by_weekday.csv",
    "spatial_temporal_hourly_normalized.csv",
    "spatial_temporal_weekday_normalized.csv",
    "spatial_temporal_hourly_cluster_normalized.csv",
    "spatial_temporal_weekday_cluster_normalized.csv",
    "spatial_temporal_weekday_hour_normalized.csv",
    "spatial_temporal_daily_all_events.csv",
    "spatial_temporal_source_file_date.csv",
    "spatial_temporal_file_date_mapping.csv",
    "spatial_temporal_date_file_mapping.csv",
    "spatial_temporal_weekday_all_vs_high_cells.csv",
    "spatial_temporal_monthly_weekday_comparison.csv",
    "spatial_temporal_source_file_weekday.csv",
    "spatial_temporal_monthly_overall.csv",
)
FIGURE_FILES = (
    "spatial_temporal_daily.png",
    "spatial_temporal_monthly.png",
    "spatial_temporal_cluster_monthly.png",
    "spatial_temporal_hourly.png",
    "spatial_temporal_weekday.png",
    "spatial_temporal_hourly_by_cluster.png",
    "spatial_temporal_weekday_by_cluster.png",
    "spatial_temporal_hourly_normalized.png",
    "spatial_temporal_weekday_normalized.png",
    "spatial_temporal_hourly_cluster_normalized.png",
    "spatial_temporal_weekday_hour_normalized.png",
    "weekday_anomaly_daily_all_events.png",
    "weekday_anomaly_all_events.png",
    "weekday_anomaly_high_cells.png",
    "weekday_anomaly_monthly_heatmap.png",
    "weekday_anomaly_source_file_counts.png",
)


def assign_grid_centers(longitude, latitude):
    """Return in-grid masks and rounded centers using the existing 0.1° grid."""
    longitude = np.asarray(longitude, dtype=np.float64)
    latitude = np.asarray(latitude, dtype=np.float64)
    inside = (
        np.isfinite(longitude)
        & np.isfinite(latitude)
        & (longitude >= LON_EDGES[0])
        & (longitude <= LON_EDGES[-1])
        & (latitude >= LAT_EDGES[0])
        & (latitude <= LAT_EDGES[-1])
    )
    longitude_center = np.full(len(longitude), np.nan, dtype=np.float64)
    latitude_center = np.full(len(latitude), np.nan, dtype=np.float64)
    if not inside.any():
        return inside, longitude_center, latitude_center

    lon_idx = np.searchsorted(LON_EDGES, longitude[inside], side="right") - 1
    lat_idx = np.searchsorted(LAT_EDGES, latitude[inside], side="right") - 1
    lon_idx[longitude[inside] == LON_EDGES[-1]] = len(LON_EDGES) - 2
    lat_idx[latitude[inside] == LAT_EDGES[-1]] = len(LAT_EDGES) - 2
    longitude_center[inside] = (
        (LON_EDGES[lon_idx] + LON_EDGES[lon_idx + 1]) / 2
    ).round(2)
    latitude_center[inside] = (
        (LAT_EDGES[lat_idx] + LAT_EDGES[lat_idx + 1]) / 2
    ).round(2)
    return inside, longitude_center, latitude_center


def _cell_key(longitude_center, latitude_center):
    """Encode rounded grid centers as collision-free integer lookup keys."""
    lon_hundredths = np.rint(np.asarray(longitude_center) * 100).astype(np.int64)
    lat_hundredths = np.rint(np.asarray(latitude_center) * 100).astype(np.int64)
    return lon_hundredths * 10_000 + lat_hundredths


def _increment_grouped(counter, frame, group_columns, suffix):
    grouped = frame.groupby(group_columns, sort=False).size()
    for key, count in grouped.items():
        if not isinstance(key, tuple):
            key = (key,)
        counter[key + (suffix,)] += int(count)


def _load_cell_assignments():
    if not HIGH_CELLS_FILE.is_file() or not CLUSTER_FILE.is_file():
        raise FileNotFoundError(
            "Spatial high-cell and DBSCAN assignment tables are required."
        )

    cells = pd.read_csv(HIGH_CELLS_FILE)
    assignments = pd.read_csv(CLUSTER_FILE)
    required = {
        "LongitudeCenter",
        "LatitudeCenter",
        "StartEventCount",
        "EndEventCount",
    }
    if not required.issubset(cells.columns):
        raise ValueError("High-concentration cell table has an unexpected schema.")
    if len(cells) != 41 or cells.duplicated(
        ["LongitudeCenter", "LatitudeCenter"]
    ).any():
        raise ValueError("Expected 41 unique high-concentration cells.")
    if (
        int(cells["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(cells["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
    ):
        raise ValueError("High-concentration endpoint totals do not reconcile.")

    assignments = assignments.loc[assignments["EpsKm"].eq(15)].copy()
    if len(assignments) != len(cells):
        raise ValueError("Expected one 15 km DBSCAN assignment per high cell.")
    for frame in (cells, assignments):
        frame["LongitudeCenter"] = frame["LongitudeCenter"].round(2)
        frame["LatitudeCenter"] = frame["LatitudeCenter"].round(2)

    cell_columns = ["LongitudeCenter", "LatitudeCenter"]
    cells = cells.merge(
        assignments[cell_columns + ["Cluster"]],
        on=cell_columns,
        how="left",
        validate="one_to_one",
    )
    if cells["Cluster"].isna().any():
        raise ValueError("Some high-concentration cells lack a DBSCAN assignment.")
    cells["Cluster"] = cells["Cluster"].astype(int)
    if set(cells["Cluster"].unique()) != {-1, 0, 1, 2}:
        raise ValueError("Unexpected baseline DBSCAN cluster labels.")
    return cells


def _scan_engineered_data(cells, parquet_files):
    dataset = ds.dataset([str(path) for path in parquet_files], format="parquet")
    required_columns = [
        "EventDate",
        "EventHour",
        "EventWeekday",
        "EventWeekdayName",
        "source_file",
        "StartLongitude",
        "StartLatitude",
        "EndLongitude",
        "EndLatitude",
        "StartPointAvailable",
        "EndPointAvailable",
    ]
    missing = set(required_columns).difference(dataset.schema.names)
    if missing:
        raise ValueError(
            "Engineered Parquet is missing required columns: "
            + ", ".join(sorted(missing))
        )

    sorted_keys = _cell_key(
        cells["LongitudeCenter"].to_numpy(),
        cells["LatitudeCenter"].to_numpy(),
    )
    order = np.argsort(sorted_keys)
    sorted_keys = sorted_keys[order]
    sorted_clusters = cells["Cluster"].to_numpy(dtype=np.int64)[order]

    counts = {
        "cell_daily": Counter(),
        "daily_endpoint": Counter(),
        "hour": Counter(),
        "weekday": Counter(),
        "weekday_hour": Counter(),
        "source_date": Counter(),
    }
    total_rows = 0
    scanner = dataset.scanner(columns=required_columns, batch_size=BATCH_SIZE)

    for batch in scanner.to_batches():
        frame = batch.to_pandas()
        total_rows += len(frame)
        dates = pd.to_datetime(frame["EventDate"], errors="coerce")
        hours = pd.to_numeric(frame["EventHour"], errors="coerce")
        weekdays = pd.to_numeric(frame["EventWeekday"], errors="coerce")
        weekday_names = frame["EventWeekdayName"].astype("string")
        if (
            dates.isna().any()
            or hours.isna().any()
            or weekdays.isna().any()
            or not hours.between(0, 23).all()
            or not weekdays.between(0, 6).all()
            or not weekday_names.isin(WEEKDAY_NAMES).all()
            or frame["source_file"].isna().any()
        ):
            raise ValueError("Invalid date, temporal feature, or source-file value.")

        date_values = dates.dt.date.to_numpy()
        source_data = pd.DataFrame(
            {"Date": date_values, "SourceFile": frame["source_file"].astype(str)}
        )
        _increment_grouped(
            counts["source_date"], source_data, ["Date", "SourceFile"], "Events"
        )

        temporal = pd.DataFrame(
            {
                "Date": date_values,
                "Hour": hours.astype(np.int8).to_numpy(),
                "Weekday": weekdays.astype(np.int8).to_numpy(),
            }
        )
        for endpoint, longitude_column, latitude_column, flag_column in (
            (
                "Start",
                "StartLongitude",
                "StartLatitude",
                "StartPointAvailable",
            ),
            ("End", "EndLongitude", "EndLatitude", "EndPointAvailable"),
        ):
            available = frame[flag_column].fillna(False).to_numpy(dtype=bool)
            longitude = pd.to_numeric(
                frame[longitude_column], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            latitude = pd.to_numeric(
                frame[latitude_column], errors="coerce"
            ).to_numpy(dtype=np.float64, na_value=np.nan)
            if (
                available
                & (~np.isfinite(longitude) | ~np.isfinite(latitude))
            ).any():
                raise ValueError(
                    f"{endpoint} availability conflicts with missing coordinates."
                )

            inside, lon_center, lat_center = assign_grid_centers(longitude, latitude)
            candidate = available & inside
            if not candidate.any():
                continue
            keys = _cell_key(lon_center[candidate], lat_center[candidate])
            positions = np.searchsorted(sorted_keys, keys)
            in_cells = positions < len(sorted_keys)
            matched = np.zeros(len(keys), dtype=bool)
            matched[in_cells] = sorted_keys[positions[in_cells]] == keys[in_cells]
            if not matched.any():
                continue

            selected_positions = np.flatnonzero(candidate)[matched]
            selected = temporal.iloc[selected_positions].copy()
            selected["LongitudeCenter"] = lon_center[selected_positions]
            selected["LatitudeCenter"] = lat_center[selected_positions]
            selected["Cluster"] = sorted_clusters[positions[matched]]

            _increment_grouped(
                counts["cell_daily"],
                selected,
                ["Date", "LongitudeCenter", "LatitudeCenter"],
                endpoint,
            )
            _increment_grouped(
                counts["daily_endpoint"], selected, ["Date"], endpoint
            )
            _increment_grouped(
                counts["hour"], selected, ["Hour", "Cluster"], endpoint
            )
            _increment_grouped(
                counts["weekday"], selected, ["Weekday", "Cluster"], endpoint
            )
            _increment_grouped(
                counts["weekday_hour"],
                selected,
                ["Weekday", "Hour"],
                endpoint,
            )

    if total_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_ROWS:,} engineered rows; "
            f"scanned {total_rows:,}."
        )
    if sum(counts["source_date"].values()) != total_rows:
        raise ValueError("Source/date aggregation does not reconcile to all rows.")
    if sum(
        count
        for (*_, endpoint), count in counts["cell_daily"].items()
        if endpoint == "Start"
    ) != EXPECTED_START_ENDPOINTS:
        raise ValueError("High-cell start endpoint aggregation failed reconciliation.")
    if sum(
        count
        for (*_, endpoint), count in counts["cell_daily"].items()
        if endpoint == "End"
    ) != EXPECTED_END_ENDPOINTS:
        raise ValueError("High-cell end endpoint aggregation failed reconciliation.")

    return counts, total_rows


def _build_tables(cells, counts):
    cell_daily_records = [
        {
            "EventDate": pd.Timestamp(date),
            "LongitudeCenter": longitude,
            "LatitudeCenter": latitude,
            "EndpointType": endpoint,
            "EndpointCount": count,
        }
        for (date, longitude, latitude, endpoint), count
        in counts["cell_daily"].items()
    ]
    cell_daily_long = pd.DataFrame(cell_daily_records)
    if cell_daily_long.empty:
        raise ValueError("No high-cell endpoint observations were found.")
    cell_daily = cell_daily_long.pivot_table(
        index=["EventDate", "LongitudeCenter", "LatitudeCenter"],
        columns="EndpointType",
        values="EndpointCount",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    cell_daily.columns.name = None
    for column in ("Start", "End"):
        if column not in cell_daily:
            cell_daily[column] = 0
    cell_daily = cell_daily.rename(
        columns={"Start": "StartEventCount", "End": "EndEventCount"}
    )
    cell_daily["TotalEventCount"] = (
        cell_daily["StartEventCount"] + cell_daily["EndEventCount"]
    )
    cell_daily = cell_daily.merge(
        cells[["LongitudeCenter", "LatitudeCenter", "Cluster"]],
        on=["LongitudeCenter", "LatitudeCenter"],
        how="left",
        validate="many_to_one",
    )
    daily_high = (
        cell_daily.groupby("EventDate", as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
        )
        .sort_values("EventDate")
    )
    daily_high["EventMonth"] = daily_high["EventDate"].dt.to_period("M").astype(str)
    monthly_high = (
        daily_high.groupby("EventMonth", as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
            ObservedDays=("EventDate", "nunique"),
        )
    )
    cluster_daily = (
        cell_daily.loc[cell_daily["Cluster"].ge(0)]
        .groupby(["EventDate", "Cluster"], as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
        )
    )
    cluster_monthly = (
        cluster_daily.assign(
            EventMonth=cluster_daily["EventDate"].dt.to_period("M").astype(str)
        )
        .groupby(["EventMonth", "Cluster"], as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
        )
    )

    cluster_ids = sorted(cells["Cluster"].unique().tolist())
    cluster_labels = {
        -1: "Noise / isolated cells",
        0: "Cluster 0",
        1: "Cluster 1",
        2: "Cluster 2",
    }
    hour_cluster = pd.DataFrame(
        [
            {
                "Hour": hour,
                "Cluster": cluster,
                "ClusterLabel": cluster_labels[cluster],
                "StartEventCount": counts["hour"].get(
                    (hour, cluster, "Start"), 0
                ),
                "EndEventCount": counts["hour"].get(
                    (hour, cluster, "End"), 0
                ),
            }
            for hour in range(24)
            for cluster in cluster_ids
        ]
    )
    hour_cluster["TotalEventCount"] = (
        hour_cluster["StartEventCount"] + hour_cluster["EndEventCount"]
    )
    hour_cluster["ClusterTotal"] = hour_cluster.groupby("Cluster")[
        "TotalEventCount"
    ].transform("sum")
    hour_cluster["PercentageWithinCluster"] = (
        hour_cluster["TotalEventCount"]
        / hour_cluster["ClusterTotal"].replace(0, np.nan)
        * 100
    )
    weekday_cluster = pd.DataFrame(
        [
            {
                "Weekday": weekday,
                "WeekdayName": WEEKDAY_NAMES[weekday],
                "Cluster": cluster,
                "ClusterLabel": cluster_labels[cluster],
                "StartEventCount": counts["weekday"].get(
                    (weekday, cluster, "Start"), 0
                ),
                "EndEventCount": counts["weekday"].get(
                    (weekday, cluster, "End"), 0
                ),
            }
            for weekday in range(7)
            for cluster in cluster_ids
        ]
    )
    weekday_cluster["TotalEventCount"] = (
        weekday_cluster["StartEventCount"] + weekday_cluster["EndEventCount"]
    )
    weekday_cluster["ClusterTotal"] = weekday_cluster.groupby("Cluster")[
        "TotalEventCount"
    ].transform("sum")
    weekday_cluster["PercentageWithinCluster"] = (
        weekday_cluster["TotalEventCount"]
        / weekday_cluster["ClusterTotal"].replace(0, np.nan)
        * 100
    )
    hourly = (
        hour_cluster.groupby("Hour", as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
        )
        .sort_values("Hour")
    )
    weekday = (
        weekday_cluster.groupby(["Weekday", "WeekdayName"], as_index=False)
        .agg(
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            TotalEventCount=("TotalEventCount", "sum"),
        )
        .sort_values("Weekday")
    )

    source_date = pd.DataFrame(
        [
            {"Date": pd.Timestamp(date), "SourceFile": source, "EventCount": count}
            for (date, source, _), count in counts["source_date"].items()
        ]
    ).sort_values(["Date", "SourceFile"])
    source_date["Weekday"] = source_date["Date"].dt.day_of_week
    source_date["WeekdayName"] = source_date["Weekday"].map(
        dict(enumerate(WEEKDAY_NAMES))
    )
    source_date["Month"] = source_date["Date"].dt.to_period("M").astype(str)
    source_date["Year"] = source_date["Date"].dt.year
    observed_dates = sorted(source_date["Date"].drop_duplicates())
    date_inventory = pd.DataFrame({"Date": observed_dates})
    date_inventory["Weekday"] = date_inventory["Date"].dt.day_of_week
    date_inventory["WeekdayName"] = date_inventory["Weekday"].map(
        dict(enumerate(WEEKDAY_NAMES))
    )
    date_inventory["Month"] = date_inventory["Date"].dt.to_period("M").astype(str)
    dates_per_weekday = (
        date_inventory.groupby(["Weekday", "WeekdayName"])
        .size()
        .rename("ObservedDateCount")
        .reset_index()
    )
    exposure = dates_per_weekday.set_index("Weekday")["ObservedDateCount"].to_dict()
    observed_date_count = len(observed_dates)

    hourly_normalized = hourly.copy()
    hourly_normalized["ObservedDateCount"] = observed_date_count
    hourly_normalized["AverageStartPerObservedDate"] = (
        hourly_normalized["StartEventCount"] / observed_date_count
    )
    hourly_normalized["AverageEndPerObservedDate"] = (
        hourly_normalized["EndEventCount"] / observed_date_count
    )
    hourly_normalized["AverageTotalPerObservedDate"] = (
        hourly_normalized["TotalEventCount"] / observed_date_count
    )
    weekday_normalized = weekday.copy()
    weekday_normalized["ObservedDateCount"] = weekday_normalized["Weekday"].map(
        exposure
    )
    weekday_normalized["AverageStartPerObservedDate"] = (
        weekday_normalized["StartEventCount"]
        / weekday_normalized["ObservedDateCount"]
    )
    weekday_normalized["AverageEndPerObservedDate"] = (
        weekday_normalized["EndEventCount"]
        / weekday_normalized["ObservedDateCount"]
    )
    weekday_normalized["AverageTotalPerObservedDate"] = (
        weekday_normalized["TotalEventCount"]
        / weekday_normalized["ObservedDateCount"]
    )
    hourly_cluster_normalized = hour_cluster[
        [
            "Cluster",
            "ClusterLabel",
            "Hour",
            "StartEventCount",
            "EndEventCount",
            "TotalEventCount",
        ]
    ].copy()
    hourly_cluster_normalized["ObservedDateCount"] = observed_date_count
    hourly_cluster_normalized["AverageStartPerObservedDate"] = (
        hourly_cluster_normalized["StartEventCount"] / observed_date_count
    )
    hourly_cluster_normalized["AverageEndPerObservedDate"] = (
        hourly_cluster_normalized["EndEventCount"] / observed_date_count
    )
    hourly_cluster_normalized["AverageTotalPerObservedDate"] = (
        hourly_cluster_normalized["TotalEventCount"] / observed_date_count
    )
    weekday_cluster_normalized = weekday_cluster[
        [
            "Cluster",
            "ClusterLabel",
            "Weekday",
            "WeekdayName",
            "StartEventCount",
            "EndEventCount",
            "TotalEventCount",
        ]
    ].copy()
    weekday_cluster_normalized["ObservedDateCount"] = (
        weekday_cluster_normalized["Weekday"].map(exposure)
    )
    weekday_cluster_normalized["AverageStartPerObservedDate"] = (
        weekday_cluster_normalized["StartEventCount"]
        / weekday_cluster_normalized["ObservedDateCount"]
    )
    weekday_cluster_normalized["AverageEndPerObservedDate"] = (
        weekday_cluster_normalized["EndEventCount"]
        / weekday_cluster_normalized["ObservedDateCount"]
    )
    weekday_cluster_normalized["AverageTotalPerObservedDate"] = (
        weekday_cluster_normalized["TotalEventCount"]
        / weekday_cluster_normalized["ObservedDateCount"]
    )
    weekday_hour_counts = counts["weekday_hour"]
    weekday_hour_normalized = pd.DataFrame(
        [
            {
                "Weekday": weekday,
                "WeekdayName": WEEKDAY_NAMES[weekday],
                "Hour": hour,
                "ObservedDateCount": exposure[weekday],
                "StartEventCount": weekday_hour_counts.get(
                    (weekday, hour, "Start"), 0
                ),
                "EndEventCount": weekday_hour_counts.get(
                    (weekday, hour, "End"), 0
                ),
            }
            for weekday in range(7)
            for hour in range(24)
        ]
    )
    weekday_hour_normalized["TotalEventCount"] = (
        weekday_hour_normalized["StartEventCount"]
        + weekday_hour_normalized["EndEventCount"]
    )
    weekday_hour_normalized["AverageTotalPerObservedDate"] = (
        weekday_hour_normalized["TotalEventCount"]
        / weekday_hour_normalized["ObservedDateCount"]
    )

    daily_all = (
        source_date.groupby("Date", as_index=False)
        .agg(
            EventCount=("EventCount", "sum"),
            SourceFileCount=("SourceFile", "nunique"),
        )
        .sort_values("Date")
    )
    daily_all["Weekday"] = daily_all["Date"].dt.day_of_week
    daily_all["WeekdayName"] = daily_all["Weekday"].map(
        dict(enumerate(WEEKDAY_NAMES))
    )
    daily_all["Month"] = daily_all["Date"].dt.to_period("M").astype(str)
    daily_all["Year"] = daily_all["Date"].dt.year
    high_daily = pd.DataFrame(
        [
            {
                "Date": pd.Timestamp(date),
                "StartEndpointCount": counts["daily_endpoint"].get(
                    (date, "Start"), 0
                ),
                "EndEndpointCount": counts["daily_endpoint"].get((date, "End"), 0),
            }
            for date in (timestamp.date() for timestamp in daily_all["Date"])
        ]
    )
    high_daily["TotalEndpointCount"] = (
        high_daily["StartEndpointCount"] + high_daily["EndEndpointCount"]
    )
    daily_anomaly = daily_all.merge(
        high_daily, on="Date", how="left", validate="one_to_one"
    )
    file_date_mapping = (
        source_date.groupby("SourceFile", as_index=False)
        .agg(
            ObservedDateCount=("Date", "nunique"),
            TotalEvents=("EventCount", "sum"),
            FirstDate=("Date", "min"),
            LastDate=("Date", "max"),
        )
        .sort_values("SourceFile")
    )
    date_file_mapping = (
        source_date.groupby("Date", as_index=False)
        .agg(
            SourceFileCount=("SourceFile", "nunique"),
            TotalEvents=("EventCount", "sum"),
        )
        .sort_values("Date")
    )
    weekday_anomaly = (
        daily_anomaly.groupby(["Weekday", "WeekdayName"], as_index=False)
        .agg(
            ObservedDateCount=("Date", "nunique"),
            MeanAllEvents=("EventCount", "mean"),
            MedianAllEvents=("EventCount", "median"),
            StdAllEvents=("EventCount", "std"),
            MeanHighCellEndpoints=("TotalEndpointCount", "mean"),
            MeanHighCellStart=("StartEndpointCount", "mean"),
            MeanHighCellEnd=("EndEndpointCount", "mean"),
            MinAllEvents=("EventCount", "min"),
            MaxAllEvents=("EventCount", "max"),
        )
        .sort_values("Weekday")
    )
    monthly_weekday = (
        daily_anomaly.groupby(["Month", "Weekday", "WeekdayName"], as_index=False)
        .agg(
            ObservedDateCount=("Date", "nunique"),
            MeanAllEvents=("EventCount", "mean"),
            MedianAllEvents=("EventCount", "median"),
            MeanHighCellEndpoints=("TotalEndpointCount", "mean"),
            MeanHighCellStart=("StartEndpointCount", "mean"),
            MeanHighCellEnd=("EndEndpointCount", "mean"),
        )
        .sort_values(["Month", "Weekday"])
    )
    source_weekday = (
        source_date.groupby(["Weekday", "WeekdayName"], as_index=False)
        .agg(
            SourceFileDateRecords=("SourceFile", "count"),
            UniqueSourceFiles=("SourceFile", "nunique"),
            MeanEventsPerFileDate=("EventCount", "mean"),
            MedianEventsPerFileDate=("EventCount", "median"),
            MinEventsPerFileDate=("EventCount", "min"),
            MaxEventsPerFileDate=("EventCount", "max"),
        )
        .sort_values("Weekday")
    )
    monthly_overall = (
        daily_anomaly.groupby("Month", as_index=False)
        .agg(
            ObservedDateCount=("Date", "nunique"),
            MeanAllEvents=("EventCount", "mean"),
            MedianAllEvents=("EventCount", "median"),
            MeanHighCellEndpoints=("TotalEndpointCount", "mean"),
        )
    )

    tables = {
        "spatial_temporal_daily.csv": daily_high.drop(columns="EventMonth"),
        "spatial_temporal_monthly.csv": monthly_high,
        "spatial_temporal_cell_daily.csv": cell_daily,
        "spatial_temporal_cluster_daily.csv": cluster_daily,
        "spatial_temporal_cluster_monthly.csv": cluster_monthly,
        "spatial_temporal_hourly.csv": hourly,
        "spatial_temporal_weekday.csv": weekday,
        "spatial_temporal_hourly_by_cluster.csv": hour_cluster,
        "spatial_temporal_weekday_by_cluster.csv": weekday_cluster,
        "spatial_temporal_observed_dates.csv": date_inventory,
        "spatial_temporal_observed_dates_by_weekday.csv": dates_per_weekday,
        "spatial_temporal_hourly_normalized.csv": hourly_normalized,
        "spatial_temporal_weekday_normalized.csv": weekday_normalized,
        "spatial_temporal_hourly_cluster_normalized.csv": hourly_cluster_normalized,
        "spatial_temporal_weekday_cluster_normalized.csv": weekday_cluster_normalized,
        "spatial_temporal_weekday_hour_normalized.csv": weekday_hour_normalized,
        "spatial_temporal_daily_all_events.csv": daily_anomaly,
        "spatial_temporal_source_file_date.csv": source_date,
        "spatial_temporal_file_date_mapping.csv": file_date_mapping,
        "spatial_temporal_date_file_mapping.csv": date_file_mapping,
        "spatial_temporal_weekday_all_vs_high_cells.csv": weekday_anomaly,
        "spatial_temporal_monthly_weekday_comparison.csv": monthly_weekday,
        "spatial_temporal_source_file_weekday.csv": source_weekday,
        "spatial_temporal_monthly_overall.csv": monthly_overall,
    }
    return tables


def validate_tables(tables):
    """Reconcile the complete Step 19–22 result set before writing it."""
    if set(tables) != set(TABLE_FILES):
        raise ValueError("Spatial-temporal table set is incomplete.")
    daily = tables["spatial_temporal_daily.csv"]
    cell_daily = tables["spatial_temporal_cell_daily.csv"]
    daily_all = tables["spatial_temporal_daily_all_events.csv"]
    source_date = tables["spatial_temporal_source_file_date.csv"]
    hourly = tables["spatial_temporal_hourly.csv"]
    weekday = tables["spatial_temporal_weekday.csv"]
    dates = tables["spatial_temporal_observed_dates.csv"]
    if (
        len(daily) != EXPECTED_OBSERVED_DATES
        or len(daily_all) != EXPECTED_OBSERVED_DATES
        or len(dates) != EXPECTED_OBSERVED_DATES
        or len(source_date) != EXPECTED_FILE_COUNT
    ):
        raise ValueError("Observed dates or source-file/date mapping failed validation.")
    if (
        int(daily["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(daily["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
        or int(cell_daily["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(cell_daily["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
    ):
        raise ValueError("High-cell endpoint totals do not reconcile.")
    if (
        int(daily_all["EventCount"].sum()) != EXPECTED_TOTAL_ROWS
        or int(source_date["EventCount"].sum()) != EXPECTED_TOTAL_ROWS
        or int(hourly["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(hourly["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
        or int(weekday["StartEventCount"].sum()) != EXPECTED_START_ENDPOINTS
        or int(weekday["EndEventCount"].sum()) != EXPECTED_END_ENDPOINTS
        or int(
            tables["spatial_temporal_weekday_hour_normalized.csv"][
                "StartEventCount"
            ].sum()
        )
        != EXPECTED_START_ENDPOINTS
        or int(
            tables["spatial_temporal_weekday_hour_normalized.csv"][
                "EndEventCount"
            ].sum()
        )
        != EXPECTED_END_ENDPOINTS
    ):
        raise ValueError("All-event, hourly, or weekday totals do not reconcile.")
    means = tables["spatial_temporal_weekday_all_vs_high_cells.csv"].set_index(
        "Weekday"
    )["MeanAllEvents"]
    for weekday_number, expected in EXPECTED_WEEKDAY_MEANS.items():
        if weekday_number not in means.index or not np.isclose(
            means.loc[weekday_number], expected, atol=0.01, rtol=0
        ):
            raise ValueError(
                f"Weekday {weekday_number} mean differs from the verified baseline."
            )
    expected_rows = {
        "spatial_temporal_hourly.csv": 24,
        "spatial_temporal_weekday.csv": 7,
        "spatial_temporal_hourly_by_cluster.csv": 96,
        "spatial_temporal_weekday_by_cluster.csv": 28,
        "spatial_temporal_observed_dates_by_weekday.csv": 7,
        "spatial_temporal_hourly_normalized.csv": 24,
        "spatial_temporal_weekday_normalized.csv": 7,
        "spatial_temporal_hourly_cluster_normalized.csv": 96,
        "spatial_temporal_weekday_cluster_normalized.csv": 28,
        "spatial_temporal_weekday_hour_normalized.csv": 168,
        "spatial_temporal_source_file_weekday.csv": 7,
    }
    for name, row_count in expected_rows.items():
        if len(tables[name]) != row_count:
            raise ValueError(f"{name} has {len(tables[name])} rows; expected {row_count}.")
    if (
        tables["spatial_temporal_file_date_mapping.csv"]["SourceFile"].nunique()
        != EXPECTED_FILE_COUNT
        or tables["spatial_temporal_date_file_mapping.csv"]["Date"].nunique()
        != EXPECTED_OBSERVED_DATES
    ):
        raise ValueError("Source-file/date mapping counts failed validation.")
    if any(frame.empty for frame in tables.values()):
        raise ValueError("At least one spatial-temporal result table is empty.")
    return True


def _output_paths():
    return (
        [TABLE_DIR / name for name in TABLE_FILES]
        + [FIGURE_DIR / name for name in FIGURE_FILES]
    )


def _validate_existing_outputs():
    table_paths = [TABLE_DIR / name for name in TABLE_FILES]
    figure_paths = [FIGURE_DIR / name for name in FIGURE_FILES]
    existing = [path for path in table_paths + figure_paths if path.exists()]
    if not existing:
        return False
    if not all(path.exists() for path in table_paths):
        raise FileExistsError(
            "Spatial-temporal tables are partial; refusing to overwrite them."
        )
    tables = {name: pd.read_csv(TABLE_DIR / name) for name in TABLE_FILES}
    validate_tables(tables)
    existing_figures = [path for path in figure_paths if path.exists()]
    if any(path.stat().st_size == 0 for path in existing_figures):
        raise ValueError("At least one existing spatial-temporal figure is empty.")
    if len(existing_figures) == len(figure_paths):
        return True
    return tables


def _write_csv(frame, path):
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def _save_figure(figure, path):
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists():
        plt.close(figure)
        return
    if temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    figure.savefig(temporary, format="png", dpi=250, bbox_inches="tight")
    plt.close(figure)
    temporary.replace(path)


def _write_figures(tables):
    daily = tables["spatial_temporal_daily.csv"]
    monthly = tables["spatial_temporal_monthly.csv"]
    cluster_monthly = tables["spatial_temporal_cluster_monthly.csv"]
    hourly = tables["spatial_temporal_hourly.csv"]
    weekday = tables["spatial_temporal_weekday.csv"]
    hourly_cluster = tables["spatial_temporal_hourly_by_cluster.csv"]
    weekday_cluster = tables["spatial_temporal_weekday_by_cluster.csv"]
    hourly_normalized = tables["spatial_temporal_hourly_normalized.csv"]
    weekday_normalized = tables["spatial_temporal_weekday_normalized.csv"]
    hourly_cluster_normalized = tables[
        "spatial_temporal_hourly_cluster_normalized.csv"
    ]
    weekday_hour_normalized = tables["spatial_temporal_weekday_hour_normalized.csv"]
    daily_all = tables["spatial_temporal_daily_all_events.csv"]
    weekday_anomaly = tables["spatial_temporal_weekday_all_vs_high_cells.csv"]
    monthly_weekday = tables["spatial_temporal_monthly_weekday_comparison.csv"]
    source_date = tables["spatial_temporal_source_file_date.csv"]

    figure, axis = plt.subplots(figsize=(14, 5))
    axis.plot(daily["EventDate"], daily["StartEventCount"], label="Start endpoints")
    axis.plot(daily["EventDate"], daily["EndEventCount"], label="End endpoints")
    axis.set(title="Daily Endpoint Activity in High-Concentration Cells", xlabel="Date")
    axis.set_ylabel("Endpoint observations")
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[0])

    figure, axis = plt.subplots(figsize=(13, 5))
    axis.bar(monthly["EventMonth"], monthly["StartEventCount"], label="Start")
    axis.bar(
        monthly["EventMonth"],
        monthly["EndEventCount"],
        bottom=monthly["StartEventCount"],
        label="End",
    )
    axis.set(title="Monthly Endpoint Activity in High-Concentration Cells")
    axis.set_ylabel("Endpoint observations")
    axis.tick_params(axis="x", rotation=45)
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[1])

    figure, axis = plt.subplots(figsize=(13, 5))
    for cluster, group in cluster_monthly.groupby("Cluster"):
        axis.plot(
            group["EventMonth"],
            group["TotalEventCount"],
            marker="o",
            label=f"Cluster {cluster}",
        )
    axis.set(title="Monthly Endpoint Activity by DBSCAN Cluster (15 km)")
    axis.set_ylabel("Endpoint observations")
    axis.tick_params(axis="x", rotation=45)
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[2])

    figure, axis = plt.subplots(figsize=(13, 5))
    axis.plot(hourly["Hour"], hourly["StartEventCount"], marker="o", label="Start")
    axis.plot(hourly["Hour"], hourly["EndEventCount"], marker="o", label="End")
    axis.set_xticks(range(24))
    axis.set(title="Hourly Endpoint Activity in High-Concentration Cells")
    axis.set_xlabel("Hour of event start (0–23)")
    axis.set_ylabel("Endpoint observations")
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[3])

    figure, axis = plt.subplots(figsize=(11, 5))
    axis.bar(weekday["WeekdayName"], weekday["StartEventCount"], label="Start")
    axis.bar(
        weekday["WeekdayName"],
        weekday["EndEventCount"],
        bottom=weekday["StartEventCount"],
        label="End",
    )
    axis.set(title="Endpoint Activity in High-Concentration Cells by Weekday")
    axis.set_ylabel("Endpoint observations")
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[4])

    for frame, x_column, filename, title in (
        (
            hourly_cluster,
            "Hour",
            FIGURE_FILES[5],
            "Hourly Activity Distribution by Cluster",
        ),
        (
            weekday_cluster,
            "WeekdayName",
            FIGURE_FILES[6],
            "Weekday Activity Distribution by Cluster",
        ),
    ):
        figure, axis = plt.subplots(figsize=(12, 5))
        for cluster, group in frame.groupby("Cluster"):
            label = group["ClusterLabel"].iloc[0]
            axis.plot(
                group[x_column],
                group["PercentageWithinCluster"],
                marker="o",
                label=label,
            )
        axis.set(title=title, ylabel="Percentage within group")
        axis.grid(alpha=0.25)
        axis.legend()
        figure.tight_layout()
        _save_figure(figure, FIGURE_DIR / filename)

    figure, axis = plt.subplots(figsize=(13, 5))
    axis.plot(
        hourly_normalized["Hour"],
        hourly_normalized["AverageStartPerObservedDate"],
        marker="o",
        label="Start endpoints",
    )
    axis.plot(
        hourly_normalized["Hour"],
        hourly_normalized["AverageEndPerObservedDate"],
        marker="o",
        label="End endpoints",
    )
    axis.set(
        title="Average Hourly Endpoint Observations per Observed Date",
        xlabel="Hour",
        ylabel="Average endpoint observations per date",
    )
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[7])

    figure, axis = plt.subplots(figsize=(11, 5))
    axis.bar(
        weekday_normalized["WeekdayName"],
        weekday_normalized["AverageTotalPerObservedDate"],
    )
    axis.set(
        title="Average Endpoint Observations per Observed Date by Weekday",
        ylabel="Average endpoint observations per date",
    )
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[8])

    figure, axis = plt.subplots(figsize=(13, 5))
    for _, group in hourly_cluster_normalized.groupby("Cluster"):
        axis.plot(
            group["Hour"],
            group["AverageTotalPerObservedDate"],
            marker="o",
            label=group["ClusterLabel"].iloc[0],
        )
    axis.set(
        title="Average Hourly Endpoint Observations per Date by Cluster",
        xlabel="Hour",
        ylabel="Average endpoint observations per date",
    )
    axis.legend()
    axis.grid(alpha=0.25)
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[9])

    heatmap = weekday_hour_normalized.pivot(
        index="WeekdayName",
        columns="Hour",
        values="AverageTotalPerObservedDate",
    ).reindex(WEEKDAY_NAMES)
    figure, axis = plt.subplots(figsize=(14, 5))
    image = axis.imshow(heatmap.to_numpy(), aspect="auto", cmap="viridis")
    axis.set(
        title="Average Endpoint Observations per Date: Weekday vs Hour",
        xlabel="Hour",
        ylabel="Weekday",
    )
    axis.set_xticks(range(24))
    axis.set_yticks(range(7), WEEKDAY_NAMES)
    figure.colorbar(image, ax=axis, label="Average endpoints per observed date")
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[10])

    figure, axis = plt.subplots(figsize=(15, 5))
    axis.plot(daily_all["Date"], daily_all["EventCount"], linewidth=0.8)
    axis.set(
        title="Daily Event Counts Across the Complete Dataset",
        xlabel="Date",
        ylabel="Event records",
    )
    axis.grid(alpha=0.25)
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[11])

    figure, axis = plt.subplots(figsize=(11, 5))
    axis.bar(
        weekday_anomaly["WeekdayName"],
        weekday_anomaly["MeanAllEvents"],
        color="slateblue",
    )
    axis.set(
        title="Mean Observed Event Count by Weekday",
        xlabel="Weekday",
        ylabel="Mean event records per observed date",
    )
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[12])

    figure, axis = plt.subplots(figsize=(11, 5))
    axis.bar(
        weekday_anomaly["WeekdayName"],
        weekday_anomaly["MeanHighCellEndpoints"],
        color="darkorange",
    )
    axis.set(
        title="Mean High-Cell Endpoint Observations by Weekday",
        xlabel="Weekday",
        ylabel="Mean endpoints per observed date",
    )
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[13])

    heatmap = monthly_weekday.pivot(
        index="Month",
        columns="WeekdayName",
        values="MeanAllEvents",
    ).reindex(columns=WEEKDAY_NAMES)
    figure, axis = plt.subplots(figsize=(12, 7))
    image = axis.imshow(heatmap.to_numpy(), aspect="auto", cmap="magma")
    axis.set(title="Mean Observed Event Counts by Month and Weekday")
    axis.set_xticks(range(7), WEEKDAY_NAMES, rotation=35, ha="right")
    axis.set_yticks(range(len(heatmap.index)), heatmap.index)
    figure.colorbar(image, ax=axis, label="Mean event records per observed date")
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[14])

    box_data = [
        source_date.loc[source_date["WeekdayName"].eq(day), "EventCount"].to_numpy()
        for day in WEEKDAY_NAMES
    ]
    figure, axis = plt.subplots(figsize=(11, 5))
    axis.boxplot(box_data, tick_labels=WEEKDAY_NAMES, showfliers=False)
    axis.set(
        title="Source-File Event Counts by Weekday",
        xlabel="Weekday",
        ylabel="Events per source-file/date",
    )
    axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    _save_figure(figure, FIGURE_DIR / FIGURE_FILES[15])


def main():
    existing_outputs = _validate_existing_outputs()
    if existing_outputs is True:
        print(
            "Existing Steps 19–22 outputs are complete and validated; "
            "no files were rewritten."
        )
        return
    if isinstance(existing_outputs, dict):
        temporary = [
            path.with_suffix(path.suffix + ".tmp")
            for path in _output_paths()
            if path.with_suffix(path.suffix + ".tmp").exists()
        ]
        if temporary:
            raise FileExistsError(
                "Refusing to continue with temporary outputs present: "
                + ", ".join(str(path) for path in temporary)
            )
        _write_figures(existing_outputs)
        if _validate_existing_outputs() is not True:
            raise ValueError("Spatial-temporal figure recovery did not complete.")
        print(
            "Validated existing tables and completed missing figures; "
            "existing outputs were not rewritten."
        )
        return
    existing = [path for path in _output_paths() if path.exists()]
    temporary = [
        path.with_suffix(path.suffix + ".tmp")
        for path in _output_paths()
        if path.with_suffix(path.suffix + ".tmp").exists()
    ]
    if existing or temporary:
        raise FileExistsError(
            "Refusing to overwrite existing or partial spatial-temporal outputs: "
            + ", ".join(str(path) for path in existing + temporary)
        )

    parquet_files = sorted(ENGINEERED_DIR.glob("*.parquet"))
    if len(parquet_files) != EXPECTED_FILE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FILE_COUNT} engineered Parquet files; "
            f"found {len(parquet_files)}."
        )
    parquet_rows = sum(
        pq.ParquetFile(path).metadata.num_rows for path in parquet_files
    )
    if parquet_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_TOTAL_ROWS:,} engineered rows; found {parquet_rows:,}."
        )

    cells = _load_cell_assignments()
    counts, total_rows = _scan_engineered_data(cells, parquet_files)
    tables = _build_tables(cells, counts)
    validate_tables(tables)

    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        _write_csv(frame, TABLE_DIR / name)
    _write_figures(tables)
    if not _validate_existing_outputs():
        raise ValueError("Spatial-temporal outputs were not fully written and validated.")

    weekday = tables["spatial_temporal_weekday_all_vs_high_cells.csv"]
    print("Steps 19–22 passed reconciliation.")
    print(f"Engineered Parquet files: {len(parquet_files):,}")
    print(f"Rows scanned: {total_rows:,}")
    print(f"Observed dates: {len(tables['spatial_temporal_observed_dates.csv']):,}")
    print(
        "High-cell endpoint totals: "
        f"start={EXPECTED_START_ENDPOINTS:,}, end={EXPECTED_END_ENDPOINTS:,}"
    )
    print(
        weekday.loc[
            weekday["Weekday"].isin([1, 4, 5]),
            ["WeekdayName", "MeanAllEvents"],
        ].to_string(index=False)
    )
    print(f"Tables written: {len(TABLE_FILES)}")
    print(f"Figures written: {len(FIGURE_FILES)}")


if __name__ == "__main__":
    main()
