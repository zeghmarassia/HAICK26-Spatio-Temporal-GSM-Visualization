# Consolidated Spatial-Temporal Findings

## 1. Project overview

The analysis contains **16,113,835 event records** from
**334 source files**. Valid event dates span **2023-03-01**
through **2024-03-30**, covering **334 observed dates**.
The data are event-triggered reports, not continuous measurements of GSM
coverage.

## 2. Data quality and preparation

- All 334 source files and 16,113,835 rows are
  represented in the validated analysis outputs.
- All records have valid event start timestamps.
- 12,710,154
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
4,034 non-empty cells and 41 selected
high-concentration cells. The selected cells contain
13,660,576
endpoint observations out of
28,807,407
endpoint observations represented in the grid. Grid cells are not equal-area.

## 4. Spatial clustering

DBSCAN was applied to the 41 selected cells, not to individual events, using
the 15 km baseline and `min_samples = 2`.

| DBSCAN group | Cells | Endpoint observations |
|---|---:|---:|
| Cluster 0 | 8 | 5,234,274 |
| Cluster 1 | 3 | 955,660 |
| Cluster 2 | 3 | 1,054,920 |
| Noise / isolated cells | 27 | Not clustered |

The sensitivity comparison is:

| Radius (km) | Clusters | Clustered cells | Noise cells |
|---|---|---|---|
| 10 | 4 | 12 | 29 |
| 15 | 3 | 14 | 27 |
| 20 | 3 | 15 | 26 |
| 25 | 3 | 16 | 25 |

Noise cells are unclustered under the selected parameters. They are not
evidence of no events or good GSM coverage, and the clusters do not reconstruct
device trajectories.

## 5. Temporal activity in high-concentration areas

The daily, monthly, hourly, weekday, and observed-date-normalized tables
reconcile to **6,152,041 start** and
**7,508,535 end** endpoint observations. The most active
observed high-cell month was
**2023-03**
(1,420,900 endpoints); the least active
observed month was
**2023-12**
(1,005,970 endpoints).

| Observed month | Observed days | Start endpoints | End endpoints | Total endpoints |
|---|---|---|---|---|
| 2023-03 | 31 | 640,067 | 780,833 | 1,420,900 |
| 2023-04 | 30 | 532,472 | 654,033 | 1,186,505 |
| 2023-05 | 31 | 616,732 | 758,718 | 1,375,450 |
| 2023-06 | 30 | 527,874 | 655,050 | 1,182,924 |
| 2023-07 | 31 | 536,675 | 656,703 | 1,193,378 |
| 2023-08 | 31 | 515,901 | 641,265 | 1,157,166 |
| 2023-09 | 30 | 509,661 | 629,961 | 1,139,622 |
| 2023-12 | 30 | 465,790 | 540,180 | 1,005,970 |
| 2024-01 | 31 | 617,535 | 750,752 | 1,368,287 |
| 2024-02 | 29 | 626,072 | 757,654 | 1,383,726 |
| 2024-03 | 30 | 563,262 | 683,386 | 1,246,648 |

The highest normalized hourly activity occurred at
**11:00**, averaging
**4,332.47 endpoint observations
per observed date** across the selected cells. Hourly averages use all
334 observed dates; weekday and weekday-hour averages
use the actual observed-date count for each weekday. Missing dates were not
imputed as zero.

## 6. Weekday activity and source-file/date mapping

The observed-date weekday means are:

| Weekday | Observed dates | Mean all-event records / observed date |
|---|---|---|
| Monday | 47 | 61,220.09 |
| Tuesday | 47 | 63,745.70 |
| Wednesday | 48 | 60,665.04 |
| Thursday | 48 | 60,814.15 |
| Friday | 48 | 8,144.62 |
| Saturday | 49 | 22,596.33 |
| Sunday | 47 | 61,942.13 |

The source-file/date mapping contains 334 unique files and
334 unique dates. Each file maps to one observed date, and
each observed date maps to one file in this dataset. Events are present in
11 calendar months. Calendar months without event records between
the observed bounds: **2023-10, 2023-11**. Their absence does not establish
good coverage.

Friday averages **8,144.62**
event records per observed date versus Tuesday's
**63,745.70**;
Saturday averages
**22,596.33**.
This is a descriptive pattern only. The available fields do not establish its
cause, fleet exposure, or network coverage.

## 7. Verified key metrics

| Category | Metric | Value | Unit |
|---|---|---|---|
| Dataset | Total events | 16,113,835 | records |
| Dataset | Source files | 334 | files |
| Dataset | Observed dates | 334 | dates |
| Data quality | Valid start timestamps | 16,113,835 | records |
| Data quality | Records with both valid endpoints | 12,710,154 | records |
| Data quality | Missing start coordinates | 3,403,186 | records |
| Data quality | Missing end coordinates | 16,862 | records |
| Data quality | Identical valid endpoints | 461,753 | records |
| Duration | Mean duration | 211.813 | seconds |
| Duration | Median duration | 110 | seconds |
| Duration | Durations exceeding 24 hours | 51 | records |
| Spatial | Grid resolution | 0.1 | degrees |
| Spatial | Non-empty grid cells | 4,034 | cells |
| Spatial | Selected high-concentration cells | 41 | cells |
| Spatial | Endpoint observations in selected cells | 13,660,576 | observations |
| Spatial | Total endpoint observations in grid | 28,807,407 | observations |
| Clustering | Baseline DBSCAN radius | 15 | km |
| Clustering | DBSCAN clusters | 3 | clusters |
| Clustering | Clustered cells | 14 | cells |
| Clustering | Noise cells | 27 | cells |
| Temporal | High-cell start endpoints | 6,152,041 | observations |
| Temporal | High-cell end endpoints | 7,508,535 | observations |
| Temporal | Peak normalized hour | 11 | hour |
| Temporal | Peak normalized hourly average | 4,332.47006 | endpoint observations per date |
| Weekday anomaly | Tuesday average events | 63,745.702128 | events per observed date |
| Weekday anomaly | Friday average events | 8,144.625 | events per observed date |
| Weekday anomaly | Saturday average events | 22,596.326531 | events per observed date |
| Weekday anomaly | Friday observed dates | 48 | dates |
| Weekday anomaly | Saturday observed dates | 49 | dates |
| Weekday anomaly | Friday reduction versus Tuesday | 87.22 | percent |
| Weekday anomaly | Saturday reduction versus Tuesday | 64.55 | percent |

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

The artifact inventory contains **44 CSV tables** and
**43 figures** (87 inventory rows). It includes the
key-metrics and analysis-summary tables but excludes
`project_artifact_inventory.csv` itself to avoid recursive self-inventory. The
current inventory count differs from the earlier notebook estimate of 35
tables; counts here are derived from the files present during this run.

See `docs/tables/project_key_metrics.csv`,
`docs/tables/project_analysis_summary.csv`, and
`docs/tables/project_artifact_inventory.csv` for the structured results.
Step 24, interactive dashboard development, remains pending.
