# Project Report

# Technical Report – HAICK 2026 GSM Visualization Challenge

## 1. Introduction

### 1.1 Project Context

This project is developed as part of the HAICK 2026 – Spatio-Temporal GSM Visualization Challenge, proposed by ATS.

The challenge focuses on analyzing fleet GPS and GSM telemetry data to identify, visualize, and understand geographical and temporal patterns of GSM signal degradation.

The available records correspond to events triggered when GSM signal strength drops below 30%.

The objective is to transform these event records into meaningful network intelligence through data processing, geospatial analysis, temporal analysis, and interactive visualization.

### 1.2 Problem Statement

Telecommunication operators need to understand where and when GSM signal degradation occurs to identify problematic areas and investigate recurring network issues.

However, the available dataset presents an important limitation: records are generated only when signal strength falls below the specified threshold.

Consequently, the absence of recorded events cannot automatically be interpreted as evidence of good network coverage. It may also indicate that no fleet vehicle visited the area or that insufficient observations were collected.

The project must therefore provide analytical visualizations while explicitly considering the limitations of the data collection process.

### 1.3 Project Objectives

The main objectives are:

- Identify geographical areas associated with GSM degradation events.
- Analyze the temporal distribution and duration of these events.
- Detect recurring patterns and potentially persistent network problems.
- Distinguish observed degradation from areas with insufficient data.
- Develop an interactive dashboard for historical and geographical exploration.
- Explore predictive analytics for future weak-signal hotspot identification as a bonus objective.

## 2. Dataset Description

### 2.1 Dataset Characteristics

The dataset consists of multiple CSV files containing event-triggered GSM telemetry records.

Each record describes a signal degradation event, including temporal information, event duration, and geographical coordinates when available.

The original dataset is confidential and is not included in the public project repository.

### 2.2 Data Schema

The expected main attributes are:

| Attribute | Description |
|---|---|
| EventDescription | Description of the event |
| EventStartDate | Event starting date |
| EventStartTime | Event starting time |
| EventEndDate | Event ending date |
| EventEndTime | Event ending time |
| EventValue | Additional event value, if available |
| TotalDuration | Total event duration |
| StartLongLat | Starting longitude and latitude |
| EndLongLat | Ending longitude and latitude |

Some files contain an additional `EventType` attribute. Its meaning and usefulness will be investigated during data validation.

### 2.3 Data Collection Limitations

Several characteristics must be considered throughout the analysis:

- Events are recorded only when GSM signal drops below 30%.
- Some geographical coordinates may be missing.
- Event durations may exceed 24 hours.
- The dataset does not provide a device identifier.
- Absence of events does not prove that an area has good network coverage.
- Fleet traversal information is not independently available in the event records.

These limitations influence the interpretation of spatial and temporal results.

## 3. Methodology

The project follows a progressive data analysis pipeline:

1. Data ingestion.
2. Data validation.
3. Exploratory Data Analysis.
4. Data cleaning.
5. Feature engineering.
6. Spatial analysis.
7. Temporal analysis.
8. Predictive analytics.
9. Interactive dashboard development.

Each stage is documented and validated before proceeding to the next.

## 4. Development Environment and Technologies

The project is implemented using Python.

The selected technologies include:

| Technology | Role |
|---|---|
| Python | Main development language |
| Pandas | Data manipulation |
| NumPy | Numerical processing |
| PyArrow | Parquet conversion and storage |
| GeoPandas | Geospatial processing |
| H3 | Spatial aggregation |
| Plotly | Interactive charts |
| Streamlit | Dashboard interface |
| Scikit-learn | Machine learning |

Some technologies are planned for subsequent stages and will be documented further once implemented.

## 5. Data Ingestion

### 5.1 Objective

The ingestion stage imports the original CSV files and converts them into Parquet format.

The original dataset contains a large number of records distributed across multiple CSV files. Processing each file independently reduces memory requirements compared with loading the entire dataset at once.

### 5.2 CSV Format Investigation

During the initial ingestion attempt, inconsistent CSV delimiters were identified.

The dataset contains:
- Comma-separated files.
- Semicolon-separated files.

Using a single delimiter for every file would cause incorrect column parsing.

To address this issue, automatic delimiter detection was implemented using the CSV header.

The ingestion script also preserves the original values as strings to avoid premature conversion of dates, durations, and geographical coordinates.

### 5.3 Ingestion Implementation

The script `src/01_ingest.py` performs the following operations:

1. Recursively discovers CSV files inside `data/raw/`.
2. Detects the delimiter of each file.
3. Reads each CSV using UTF-8 BOM-compatible encoding.
4. Preserves source values as strings.
5. Adds the source filename for traceability.
6. Converts each file into an individual Parquet file.
7. Records file-level processing information.
8. Generates an ingestion inventory.

### 5.4 Ingestion Results

The first successful ingestion processed the complete set of available CSV files.

| Metric | Result |
|---|---:|
| CSV files discovered | 334 |
| Successfully processed files | 334 |
| Failed files | 0 |
| Total records | 16,113,835 |
| Comma-separated files | 184 |
| Semicolon-separated files | 150 |
| Files with 9 original columns | 332 |
| Files with 10 original columns | 2 |

All 334 files were successfully converted into Parquet format.

### 5.5 Schema Variation

Two files contain an additional `EventType` attribute, while the other 332 files contain the nine main attributes.

This variation was preserved during ingestion rather than removing the additional attribute.

Its meaning and relevance will be examined during data validation.

### 5.6 Generated Outputs

The ingestion process generates:

- `data/interim/raw_parquet/`: individual Parquet files corresponding to the original CSV files.
- `data/interim/file_inventory.csv`: an inventory containing source filenames, row counts, file sizes, detected delimiters, column counts, and processing status.

These generated files remain private because they contain information derived from the confidential dataset.

## 6. Data Validation

### 6.1 Objective

The validation stage aims to assess the completeness and structural consistency of the ingested dataset before performing exploratory analysis and data cleaning.

The validation script, `src/02_validate.py`, scans the generated Parquet files and calculates missing-value statistics for each column.

### 6.2 Validation Results

The validation process successfully scanned all 334 Parquet files, covering 16,113,835 records.

The results revealed the following:

| Attribute | Missing Records | Missing Percentage |
|---|---:|---:|
| EventEndDate | 106 | 0.001% |
| EventEndTime | 106 | 0.001% |
| EventValue | 107 | 0.001% |
| TotalDuration | 107 | 0.001% |
| StartLongLat | 3,403,186 | 21.120% |
| EndLongLat | 16,862 | 0.105% |

No empty strings were detected in the inspected columns.

### 6.3 Main Observations

The most significant finding concerns the geographical coordinates.

Approximately 21.12% of records have missing starting coordinates, compared with only 0.105% having missing ending coordinates.

This difference is important for subsequent spatial analysis.

Records with partial geographical information should not automatically be discarded because they may still contribute to temporal analysis or provide a valid geographical endpoint.

The temporal attributes are highly complete, with only 106 records missing ending dates and times.

### 6.4 Schema Variation

The additional `EventType` column is present in two files, covering 126,735 records.

Its meaning and potential analytical relevance remain to be investigated.

### 6.5 Validation Limitations and Next Steps

This initial validation examines missing values and empty strings. It does not yet establish that all non-missing values are valid.

Further checks are required for:

- Date and time format consistency.
- Chronological consistency between event start and end.
- Duration parsing and consistency.
- Longitude and latitude validity.
- Malformed geographical coordinates.
- Duplicate records.
- The meaning and distribution of `EventType`.

These checks will be performed before finalizing the cleaning strategy.

## 7. Exploratory Data Analysis

### 7.1 Event Distribution Analysis

**Objective:** Measure how cleaned event records are distributed across source Parquet files and identify unusually sparse or dense files.

**Methodology:** PyArrow read the row count metadata for every cleaned Parquet file. The analysis used the 334 file-level counts only, avoiding loading event-level records or coordinates into memory.

**Findings:**

| Metric | Result |
|---|---:|
| Source files | 334 |
| Cleaned records | 16,113,835 |
| Mean records per file | 48,245.01 |
| Median records per file | 60,395.50 |
| Minimum records per file | 14 |
| Maximum records per file | 76,364 |
| Standard deviation | 24,602.47 |
| Robust low threshold | 21,950.94 |
| Robust high threshold | 98,840.06 |
| Robust unusually low files | 78 |
| Robust unusually high files | 0 |
| 1.5 IQR outlier files | 0 |

The lowest counts occur in files with 14, 37, 49, 58, 79, and 128 records. The median is higher than the mean, indicating that sparse files pull the mean downward.

Under the median/MAD robust rule, 78 files are below 21,950.94 events and none exceed 98,840.06. In contrast, the standard 1.5 IQR rule identifies no outliers. This difference demonstrates that a file-count threshold is method-dependent and should not be treated as evidence of corruption.

**Interpretation:**

Most source files contain tens of thousands of events, while a smaller subset contains very few records. This may reflect source extraction coverage or file partitioning rather than network behavior. File counts alone cannot establish whether an area has good or poor GSM coverage.

**Limitations:**

The cleaned Parquet names are the only source-file identifiers available. The outlier labels are descriptive robust-statistical classifications, not evidence of corrupt or invalid files.

The aggregate figures are stored in:

- `figures/eda_event_counts_lowest_highest.png`
- `figures/eda_event_count_histogram.png`
- `figures/eda_event_count_boxplot.png`

### 7.2 Event Descriptions and Values Analysis

**Objective:** Analyze event categories and determine the completeness and distribution of `EventValue`, while treating `EventType` coverage cautiously.

**Methodology:** PyArrow and Pandas read only `EventDescription` and `EventValue` from cleaned Parquet batches. Event descriptions and integer value frequencies were aggregated exactly. Quartiles were derived from the exact frequency distribution. `EventType` was investigated from the two original raw Parquet files that contain the column.

**Findings:**

| Metric | Result |
|---|---:|
| Distinct EventDescription values | 1 |
| `Signal GSM < 30%` records | 16,113,835 |
| Numeric EventValue records | 16,113,728 |
| Missing EventValue records | 107 |
| Missing EventValue percentage | 0.000664% |
| Distinct numeric EventValue values | 30 |
| EventValue minimum | 0 |
| EventValue maximum | 29 |
| EventValue mean | 26.426870 |
| EventValue sample standard deviation | 3.650639 |
| EventValue Q1 | 26 |
| EventValue median | 28 |
| EventValue Q3 | 29 |

The most frequent EventValue is 29 at 5,102,262 records (31.664069%), followed by 28 at 3,291,485 records (20.426589%).

Only `00143.parquet` and `00306.parquet` contain `EventType`. Together they contain 126,735 records. Every record has `EventType = Detail`; no missing value is observed in those files. The cleaned unified schema does not contain `EventType`, and the two files do not represent all 334 source partitions.

In the two raw files, the only description/type pair is `Signal GSM < 30%` / `Detail`, covering all 126,735 records.

**Interpretation:**

`EventDescription` has no category variation in the cleaned dataset. `EventValue` is numeric and discrete on a 0-29 scale, with higher values occurring more frequently. The challenge context indicates event-triggered GSM degradation below 30%, but no separate metadata defines the unit or physical meaning of `EventValue`. It is therefore reported as a numeric event value, not confirmed as signal strength.

**Limitations:**

- The `EventDescription` analysis covers only the observed cleaned records.
- The data does not establish a missing or abnormal category for the 332 files without `EventType`.
- 107 missing EventValue records are excluded from numeric statistics.
- EventValue-versus-description comparisons are not meaningful because only one description exists.

The aggregate figures are stored in:

- `figures/eda_event_description_frequency.png`
- `figures/eda_event_description_percentage.png`
- `figures/eda_event_value_frequency.png`
- `figures/eda_event_value_percentage.png`

### 7.3 Event Duration Analysis

**Objective:** Analyze cleaned elapsed durations, duration categories, extreme values, and consistency with event timestamps.

**Methodology:** The cleaned `DurationSeconds` field was aggregated in 250,000-row Parquet batches. Missing and malformed durations remained separate. Percentiles and IQR fences were calculated from exact duration frequencies. Timestamp consistency used the existing start/end timestamp fields and a 1-second comparison tolerance.

**Findings:**

| Metric | Result |
|---|---:|
| Total records | 16,113,835 |
| Valid durations | 16,113,728 |
| Missing durations | 107 |
| Malformed durations | 0 |
| Minimum | 0 seconds |
| Maximum | 2,757,028 seconds |
| Mean | 211.813 seconds |
| Median | 110 seconds |
| Sample standard deviation | 1,442.534 seconds |
| Q1 | 44 seconds |
| Q3 | 254 seconds |
| IQR | 210 seconds |
| Lower 1.5-IQR fence | -271 seconds |
| Upper 1.5-IQR fence | 569 seconds |
| P90 | 498 seconds |
| P95 | 727 seconds |
| P99 | 1,410 seconds |
| IQR outlier records | 1,281,647 |
| IQR outlier percentage | 7.953758% |
| Durations above 24 hours | 51 |
| Durations above 7 days | 14 |
| Valid start timestamps | 16,113,835 |
| Valid end timestamps | 16,113,729 |
| Missing start timestamps | 0 |
| Missing end timestamps | 106 |
| Valid timestamp pairs | 16,113,729 |
| Negative timestamp intervals | 3 |
| Missing-duration exclusions | 107 |
| Duration comparisons performed | 16,113,725 |
| Matching duration comparisons | 16,113,725 |
| Duration mismatches at 1-second tolerance | 0 |

The maximum duration is 765 hours 50 minutes 28 seconds.

| Duration category | Records | Percentage |
|---|---:|---:|
| Less than 1 minute | 4,887,408 | 30.330709% |
| 1-5 minutes | 7,900,703 | 49.030882% |
| 5-30 minutes | 3,248,855 | 20.162032% |
| 30 minutes-1 hour | 70,211 | 0.435722% |
| 1-6 hours | 6,438 | 0.039954% |
| 6-24 hours | 62 | 0.000385% |
| More than 24 hours | 51 | 0.000317% |

The category counts sum to all 16,113,728 valid durations.

**Interpretation:**

Most durations are short: 79.361591% are less than 5 minutes. The median is 110 seconds, while the mean is 211.813 seconds because of the right-skewed tail. With Q1 44 seconds and Q3 254 seconds, the IQR is 210 seconds and the 1.5-IQR upper fence is 569 seconds. The rule identifies 1,281,647 records above this fence. These are statistical outliers, not automatically erroneous records. The 51 durations above 24 hours and 14 above 7 days require further domain review.

No negative duration values are present. All 16,113,725 performed duration comparisons agree within one second. This result does not cover 107 missing-duration records or 3 negative timestamp intervals. The 106 missing-end-timestamp records overlap entirely with missing-duration records: they are not an additional independent exclusion. The 3 negative intervals are reported separately and excluded from duration comparisons.

**Limitations:**

- 107 missing durations are excluded from duration statistics and mismatch comparisons.
- The 106 missing-end-timestamp records are entirely within the missing-duration set.
- The IQR upper fence is strongly affected by the concentration of short durations.
- Only one EventDescription exists, so duration comparison by description cannot reveal category differences.
- Timestamp mismatches are assessed only under the documented 1-second tolerance.

The aggregate figures are stored in:

- `figures/eda_duration_histogram.png`
- `figures/eda_duration_log_histogram.png`
- `figures/eda_duration_boxplot.png`
- `figures/eda_duration_categories.png`
- `figures/eda_duration_by_description.png`

## 8. Data Cleaning and Feature Engineering

### 8.1 Approved Cleaning Rules

The cleaning strategy is conservative and non-destructive. Original values remain available for traceability; normalized fields and derived quality flags support downstream analysis.

| Data area | Rule | Validation outcome | Downstream action |
|---|---|---|---|
| Strings | Trim whitespace and convert empty strings to missing | No empty strings observed | Apply consistently to text fields |
| Start coordinates | Missing, malformed, or out-of-range values become missing | 21.12% missing; 102 malformed; no out-of-range values | Keep for non-spatial analysis |
| End coordinates | Missing, malformed, or out-of-range values become missing | 0.105% missing; 111 malformed; no out-of-range values | Keep records with a valid endpoint |
| Coordinate ranges | Longitude `[-180, 180]`; latitude `[-90, 90]` | No out-of-range endpoints | Never clip or reconstruct invalid coordinates |
| Timestamps | Parse `DD/MM/YYYY` dates and `HH:MM:SS` times | 106 invalid end timestamps; no invalid start timestamps | Preserve invalid endpoints as missing |
| Negative intervals | Flag end-before-start records | 3 records | Do not automatically reverse timestamps |
| Durations | Parse elapsed `HH:MM:SS`, including hours above 24 | 107 missing; no malformed values; 51 above 24 hours | Preserve values and add mismatch flags |
| Duration consistency | Compare duration to elapsed time within 1 second | 0 mismatches | Do not overwrite reported durations |
| Exact duplicates | Count and flag exact duplicate records | 884 duplicates in 40 batches | Preserve until duplicate source behavior is confirmed |
| EventType | Preserve and normalize missing values | `Detail` in 126,735 records across two files | Limited additional coverage |

Rules and rationale are documented as [D014 in the decisions log](decisions.md).


*To be completed.*

This section will explain the cleaning rules, timestamp construction, duration processing, coordinate extraction, and engineered analytical features.

## 9. Spatial and Temporal Analysis

### 9.1 Geographic Distribution and Grid Aggregation (Step 14)

**Objective:** Describe the geographic distribution of recorded event endpoints without plotting all event records individually.

**Methodology:** The engineered Parquet dataset was scanned in batches of 100,000 records. Valid start and end coordinates were aggregated independently into a regular 0.1-degree longitude/latitude grid. The same geographic extent was used for both distributions:

- Longitude: -8.5° to 38.3°.
- Latitude: -6.7° to 38.4°.

The grid is an angular grid rather than an equal-area grid. Counts represent coordinate observations, not unique events. A single event may contribute a start observation and an end observation, potentially to different cells.

**Processing results:**

| Metric | Result |
|---|---:|
| Engineered Parquet files scanned | 334 |
| Start-coordinate observations included | 12,710,545 |
| End-coordinate observations included | 16,096,862 |
| Valid start coordinates outside the selected map extent | 2 |
| Non-empty grid cells across the two distributions | 4,034 |
| Grid resolution | 0.1° |

The two start coordinates outside the map extent were excluded from this visualization and aggregation only. They remain in the engineered dataset and are retained for traceability. The grid totals reconcile with the observations included in the maps.

**Interpretation:** The endpoint distributions are geographically uneven, with strong concentrations in the northern portion of the displayed extent and lower counts in more southerly areas. Start and end distributions show broadly similar large-scale patterns, although their cell-level counts are not identical.

These patterns describe where recorded event endpoints occur. They cannot independently distinguish network conditions from fleet activity, observation frequency, or the routes covered by the fleet. Areas with few or no recorded endpoints must not be interpreted as confirmed good-coverage areas.

**Outputs:**

- `figures/spatial_event_density_start_end.png`
- `tables/spatial_event_density_grid.csv`

### 9.2 High-Concentration Cell Identification (Step 15)

**Objective:** Rank grid cells by the combined number of start- and end-coordinate observations and identify the most concentrated cells for further investigation.

**Methodology:** For each non-empty cell, the start and end observation counts were added to produce a combined endpoint-observation count. The 99th-percentile threshold was 168,110.62 observations. The top 1% by rank, rounded up, contained 41 cells; this matched the 41 cells meeting or exceeding the calculated 99th-percentile threshold.

**Findings:**

| Metric | Result |
|---|---:|
| Non-empty grid cells | 4,034 |
| Cells in the top 1% | 41 |
| 99th-percentile threshold | 168,110.62 |
| Combined endpoint observations in the 41 cells | 13,660,576 |
| Total endpoint observations represented in the grid | 28,807,407 |
| Share represented by the 41 cells | Approximately 47.4% |

The highest-ranked cell is centered at longitude 3.05° and latitude 36.75°, with 817,692 start observations and 965,223 end observations, for a combined 1,782,915 endpoint observations. Other high-count cells occur around longitude 3°–3.3° and latitude 36.7°, around longitude 6°–6.7° and latitude 35.5°–36.4°, and in several additional locations across the study extent.

**Interpretation:** A relatively small share of the non-empty grid cells accounts for a substantial share of the recorded endpoint observations. This demonstrates a highly uneven spatial distribution of observed endpoints.

The 99th-percentile rule is an exploratory ranking method, not a statistical significance test. These cells are therefore described as *high-concentration cells*, not statistically confirmed GSM coverage hotspots. Combined counts can include two observations from the same event, one for each endpoint, and must not be described as counts of unique events.

**Outputs:**

- `figures/spatial_top_20_concentration_cells.png`
- `tables/spatial_top_concentration_cells.csv`
- `tables/spatial_high_concentration_cells.csv`

### 9.3 High-Concentration Map and Start/End Comparison (Step 16)

**Objective:** Visualize the 41 high-concentration cells and compare their start- and end-coordinate observation counts.

**Methodology:** The 41 cells were mapped using separate start and end observation layers. A shared logarithmic color scale was used to make the two distributions more directly comparable. The comparison table was ranked by combined endpoint-observation count.

**Findings:**

All ten highest-ranked cells have more end-coordinate observations than start-coordinate observations. The end-to-start ratios in these ten cells range from approximately 1.155 to 1.337.

For the highest-ranked cell, centered at (3.05°, 36.75°):

| Measure | Count |
|---|---:|
| Start-coordinate observations | 817,692 |
| End-coordinate observations | 965,223 |
| End minus start | 147,531 |
| End-to-start ratio | 1.180 |

**Interpretation:** The comparison indicates that the spatial distributions of start and end endpoints differ in magnitude within the highest-concentration cells. The consistent excess of end observations across the ten highest-ranked cells is a descriptive feature of these aggregated data.

It does not establish a direction of travel, vehicle movement, or a causal network effect. Individual device identities and continuous trajectories are unavailable, and each event's start and end endpoints are not evidence of a route between records.

**Outputs:**

- `figures/spatial_high_concentration_map.png`
- `tables/spatial_start_end_comparison.csv`

### 9.4 Temporal Analysis

Temporal distribution analysis and further temporal aggregation, recurrence analysis, and comparisons across observation periods will be documented in this section after the corresponding results are incorporated into the current report.

## 10. Predictive Analytics

To be completed if implemented.

This section will describe the predictive or anomaly detection approach, model evaluation, limitations, and uncertainty.

## 11. Interactive Dashboard

To be completed after dashboard implementation.

This section will present the dashboard architecture, main components, interactive filters, visualizations, and analytical capabilities.

## 12. Limitations and Interpretation

The analysis is based on event-triggered telemetry rather than continuous GSM measurements.

Therefore, the results describe observed signal degradation events, not complete GSM coverage across all geographical areas.

Areas without recorded events must not automatically be classified as having healthy network coverage.

The absence of a device identifier also prevents reliable reconstruction of individual device trajectories from consecutive records.

These limitations will be explicitly communicated through the dashboard and its accompanying documentation.

## 13. Conclusion

To be completed after the implementation and evaluation of the complete project.

## 14. References

HAICK 2026 – Spatio-Temporal GSM Visualization Challenge, proposed by ATS.

Official competition page: https://www.kaggle.com/competitions/haick-2026-spatio-temporal-gsm-visualization/