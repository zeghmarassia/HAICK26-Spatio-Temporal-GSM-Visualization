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

### 7.1 Event Distribution by Source File

**Objective:** Examine how the 16,113,835 event records are distributed across the 334 source files.

**Methodology:** The cleaned Parquet dataset was scanned in batches, aggregating record counts by `source_file`. No event-level records were removed for this analysis.

**Findings:**

| Metric | Result |
|---|---:|
| Source files | 334 |
| Total records | 16,113,835 |
| Highest file count | 76,364 |
| Second-highest file count | 76,033 |
| Third-highest file count | 73,956 |

The highest counts were observed in March 2023 and February–March 2024 source files. The file-level distribution is also saved in `data/processed/eda_event_counts_by_source.csv`.

**Interpretation and limitations:** File-level event counts describe the volume of records in each source file. They do not establish network quality, geographical coverage, or data corruption. Low counts may reflect reporting or extraction coverage. The analysis does not interpret a low-count file as evidence of good GSM coverage.

Figures:
- `figures/eda_event_counts_lowest_highest.png`
- `figures/eda_event_count_histogram.png`
- `figures/eda_event_count_boxplot.png`

### 7.2 Event Descriptions, Values, and Types

**Objective:** Examine the observed event description, the distribution of numeric `EventValue`, and the limited availability of `EventType`.

**Methodology:** The cleaned Parquet files were scanned in batches. `EventValueNumeric` was used for the authoritative numeric distribution so that textual representations such as `29.0` and `29.00` are treated as the same numeric value. `EventType` was counted where present.

**Findings:**

| Metric | Result |
|---|---:|
| Total records | 16,113,835 |
| Distinct event descriptions | 1 |
| `Signal GSM < 30%` records | 16,113,835 |
| Valid numeric EventValue records | 16,113,728 |
| Missing or invalid numeric EventValue | 107 |
| Distinct numeric EventValue values | 30 |
| Numeric range | 0–29 |
| Most frequent value | 29 (5,102,262; 31.6641%) |
| Second most frequent value | 28 (3,291,485; 20.4266%) |

The next most frequent values are 27 (2,253,345; 13.9840%), 26 (1,547,352; 9.6027%), and 25 (1,066,239; 6.6170%). The normalized frequency table is stored in `data/processed/eda_event_value_frequency_normalized.csv`.

`EventType` is present in only 126,735 records from two source files. The only observed value is `Detail`. Its absence from the other files is a schema variation and must not be treated as missing data in those files.

**Interpretation:** `EventDescription` has no category variation in this dataset. `EventValue` is a discrete numeric variable with 30 observed values. Although the challenge context describes events triggered below a 30% GSM signal threshold, the available schema does not independently establish the unit or exact physical meaning of `EventValue`. In accordance with decision D015, this report therefore calls it a numeric event value and does not label it confirmed signal strength.

**Limitations:** Missing numeric values are excluded from the value-frequency percentages. `EventType` coverage is limited to two files and cannot be generalized to all source records.

Figures:
- `figures/eda_event_description_frequency.png`
- `figures/eda_event_description_percentage.png`
- `figures/eda_event_value_frequency.png`
- `figures/eda_event_value_percentage.png`

### 7.3 Event Duration Analysis

**Objective:** Describe elapsed event durations, their distribution, and the consistency checks performed against event timestamps.

**Methodology:** `DurationSeconds` was analyzed from cleaned Parquet data in batches. Missing values were excluded from duration statistics. Percentiles and IQR outliers were calculated from valid duration observations. Durations were categorized using the boundaries implemented in the Kaggle EDA cell.

**Findings:**

| Metric | Result |
|---|---:|
| Total records | 16,113,835 |
| Valid durations | 16,113,728 |
| Missing or invalid durations | 107 |
| Malformed durations | 0 |
| Negative timestamp intervals | 3 |
| Duration mismatches (pipeline flag) | 0 |
| Mean | 211.813 seconds |
| Median | 110 seconds |
| Standard deviation | 1,442.534 seconds |
| Minimum | 0 seconds |
| Q1 | 44 seconds |
| Q3 | 254 seconds |
| P90 | 498 seconds |
| P95 | 727 seconds |
| P99 | 1,410 seconds |
| Maximum | 2,757,028 seconds |
| IQR outlier records | 1,281,647 |
| Durations above 24 hours | 51 |
| Durations above 7 days | 14 |

The notebook output displayed `duration_comparable` in scientific notation (`1.611372e+07`), which does not expose the exact integer. The exact count should be taken from `eda_duration_summary.csv`; it is intentionally not reproduced here. The negative interval count is reported separately.

The duration categories used by the regenerated analysis are: under 1 minute; 1–5 minutes; 5–15 minutes; 15–60 minutes; 1–24 hours; and over 24 hours. Their exact counts and percentages are available in `data/processed/eda_duration_categories.csv`.

**Interpretation:** The median duration is 110 seconds, while the mean is higher at approximately 211.8 seconds, indicating a right-skewed distribution. IQR outliers are statistical flags, not proof of erroneous records. The 51 events exceeding 24 hours and the 14 exceeding 7 days are retained and should not be removed without domain evidence.

The timestamp comparison reports zero mismatches under the pipeline's one-second tolerance. Three negative timestamp intervals are flagged separately; they should not be silently repaired. The missing-duration records are excluded from duration statistics.

**Limitations:** The output summary's scientific notation obscures the exact number of comparable records. Consult the saved CSV before publishing that count. The regenerated category boundaries differ from those in the earlier draft of this report; use the new category CSV rather than the old category table.

Figures:
- `figures/eda_duration_histogram.png`
- `figures/eda_duration_log_histogram.png`
- `figures/eda_duration_boxplot.png`
- `figures/eda_duration_categories.png`
- `figures/eda_duration_by_description.png`

### 7.4 Coordinate Completeness and Quality

**Objective:** Quantify the availability and validity of start and end coordinates, and determine which records are eligible for analyses requiring both endpoints.

**Findings:**

| Coordinate category | Records | Percentage |
|---|---:|---:|
| Both coordinates valid | 12,710,154 | 78.8773% |
| Start only valid | 393 | 0.0024% |
| End only valid | 3,386,708 | 21.0174% |
| Neither coordinate valid | 16,580 | 0.1029% |

Individual coordinate quality:

| Coordinate | Missing | Malformed | Out of range | Valid |
|---|---:|---:|---:|---:|
| Start | 3,403,186 | 102 | 0 | 12,710,547 |
| End | 16,862 | 111 | 0 | 16,096,862 |

There are 461,753 records with identical valid start and end coordinates (2.8656% of all records).

**Interpretation:** Analyses requiring both endpoints can use at most 12,710,154 records under the current validity rules. Endpoint-specific analyses may use records with a valid endpoint even when the other endpoint is unavailable. Temporal analyses should retain records regardless of coordinate completeness. Identical endpoints do not establish that a device was stationary or that a coordinate is erroneous.

**Limitations:** Coordinate validity here means successful parsing and compliance with global longitude/latitude ranges. It does not independently verify GPS accuracy or geographic plausibility within the operating region.

Figures:
- `figures/eda_coordinate_completeness_categories.png`
- `figures/eda_coordinate_validity.png`
- `figures/eda_coordinate_completeness_by_description.png`
- `figures/eda_identical_coordinates.png`
- `figures/eda_coordinate_missingness.png`

### 7.5 Temporal Distribution

**Objective:** Describe when recorded events occur and assess the completeness of event start timestamps.

**Findings:**

| Metric | Result |
|---|---:|
| Total records | 16,113,835 |
| Valid start timestamps | 16,113,835 (100%) |
| Missing or invalid start timestamps | 0 |
| First event | 2023-03-01 00:00:06 |
| Last event | 2024-03-30 23:58:48 |
| Dates represented in daily aggregation | 334 |
| Mean events per represented date | 48,245 |
| Median events per represented date | 60,395.5 |
| Minimum events on a represented date | 14 |
| Maximum events on a represented date | 76,364 |

The yearly totals are 11,391,318 events in 2023 and 4,722,517 in 2024. Monthly totals are available in `data/processed/temporal_by_month.csv`. The month table contains gaps in the reporting sequence (including October and November 2023); these gaps must not be interpreted as zero events or good coverage.

By hour, the largest recorded counts occur from 09:00 to 11:00, with the maximum at 11:00 (1,829,450 events). Counts are lower overnight. The weekday distribution is uneven, with Friday substantially lower than the other weekdays. These differences may reflect the observation and reporting process and should not be interpreted as direct evidence of network behavior.

**Rolling mean note:** The daily table contains 334 observed dates. The generated rolling average was calculated over successive rows in that observed-date table, not necessarily over seven consecutive calendar days. It must therefore be described as a seven-observed-day rolling mean, not a seven-calendar-day rolling mean.

**Limitations:** The dataset has temporal reporting gaps and does not provide independent fleet-traversal or exposure information. Event counts describe recorded events only. They do not establish continuous coverage quality or event rates per vehicle, route, or population.

Figures:
- `figures/eda_temporal_yearly.png`
- `figures/eda_temporal_monthly.png`
- `figures/eda_temporal_weekday.png`
- `figures/eda_temporal_hourly.png`
- `figures/eda_temporal_daily.png`

## 8. Data Cleaning and Feature Engineering

### 8.1 Approved Cleaning Rules

The cleaning strategy is conservative and non-destructive. Original values remain available for traceability, while normalized fields and derived quality flags support downstream analysis.

| Data area | Rule | Validation outcome | Downstream action |
|---|---|---|---|
| Strings | Preserve original values and normalize fields where required | No empty strings observed during validation | Retain original fields for traceability |
| Start coordinates | Parse longitude and latitude; flag missing or malformed values | 21.12% missing; 102 malformed; no out-of-range values | Keep records for non-spatial analysis |
| End coordinates | Parse longitude and latitude; flag missing or malformed values | 0.105% missing; 111 malformed; no out-of-range values | Keep records with valid endpoints for spatial analysis |
| Coordinate ranges | Validate longitude `[-180, 180]` and latitude `[-90, 90]` | No out-of-range endpoints | Never clip or reconstruct invalid coordinates |
| Timestamps | Parse `DD/MM/YYYY` dates and `HH:MM:SS` times | No invalid start timestamps; 106 missing or invalid end timestamps | Preserve records with incomplete timestamps |
| Negative intervals | Flag records where the end timestamp precedes the start timestamp | 3 records | Do not automatically reverse timestamps |
| Durations | Parse elapsed `HH:MM:SS`, including durations exceeding 24 hours | 107 missing or invalid; 51 durations above 24 hours | Preserve reported values and derive duration in seconds |
| Duration consistency | Compare reported duration with timestamp-derived elapsed time using a 1-second tolerance | 0 mismatches | Do not overwrite reported durations |
| Exact duplicates | Count and flag exact duplicate records | 884 duplicates identified in 40 processing batches | Preserve until duplicate source behavior is confirmed |
| EventType | Preserve the field and normalize its schema across files | `Detail` in 126,735 records across two files | Treat absence in other files as schema variation |

The cleaning rules and their rationale are documented in [D014 in the decisions log](decisions.md).

### 8.2 Cleaning Pipeline Implementation

A Kaggle-compatible cleaning pipeline was implemented and executed across all 334 source CSV files using 100,000-row processing batches.

The pipeline generated:

- 334 raw Parquet files.
- 334 cleaned Parquet files.
- 16,113,835 processed records.
- Zero failed source files.

The cleaned dataset preserves all original columns and adds normalized fields for downstream analysis, including:

- Parsed start and end timestamps.
- Duration in seconds.
- Numeric `EventValue`.
- Parsed start and end longitude and latitude.
- Coordinate validity flags.
- Coordinate completeness categories.
- Duration and timestamp consistency flags.

The resulting dataset was verified against the original ingestion output. All 16,113,835 records were preserved.

This is the current executable cleaning workflow. It should not be described as an exact reproduction of an earlier cleaning script unless that script is recovered and compared directly.

### 8.3 Feature Engineering Overview

Feature engineering was performed on the cleaned Parquet dataset to prepare the data for spatial, temporal, and subsequent analytical tasks.

The process preserved all existing columns and introduced 12 derived features.

| Feature | Description |
|---|---|
| `EventDate` | Date extracted from the event start timestamp |
| `EventYear` | Year of the event |
| `EventMonth` | Month of the event |
| `EventDay` | Day of the month |
| `EventHour` | Hour of the event |
| `EventWeekday` | Numeric day of the week |
| `EventWeekdayName` | Weekday name |
| `IsWeekend` | Indicates whether the event occurred on a weekend |
| `DurationCategory` | Groups events into duration intervals |
| `StartPointAvailable` | Indicates whether valid start coordinates are available |
| `EndPointAvailable` | Indicates whether valid end coordinates are available |
| `EndpointSeparationKm` | Haversine distance between valid start and end coordinates, in kilometres |

### 8.4 Duration Categorization

Events were grouped into six duration categories:

| Category | Duration interval |
|---|---|
| Under 1 minute | Less than 60 seconds |
| 1–5 minutes | 60 to less than 300 seconds |
| 5–15 minutes | 300 to less than 900 seconds |
| 15–60 minutes | 900 to less than 3,600 seconds |
| 1–24 hours | 3,600 to less than 86,400 seconds |
| Over 24 hours | 86,400 seconds or more |

Missing or invalid durations and records with negative timestamp intervals were left unclassified rather than assigned misleading categories.

The resulting distribution was:

| Duration category | Event count |
|---|---:|
| Under 1 minute | 4,887,407 |
| 1–5 minutes | 7,900,702 |
| 5–15 minutes | 2,815,361 |
| 15–60 minutes | 503,704 |
| 1–24 hours | 6,500 |
| Over 24 hours | 51 |
| Missing or invalid | 110 |

### 8.5 Endpoint Separation

The distance between valid start and end coordinates was calculated using the Haversine formula, with an Earth radius of 6,371.0088 km.

This feature represents geographic separation between the two reported endpoints. It must not be interpreted as actual vehicle travel distance or reconstructed movement because the dataset does not provide device identifiers or continuous trajectories.

The calculation produced the following results:

| Metric | Result |
|---|---:|
| Valid endpoint pairs | 12,710,154 |
| Mean separation | 2.4628 km |
| Median separation | 0.3009 km |
| Standard deviation | 29.2481 km |
| Minimum separation | 0 km |
| Maximum separation | 16,413.8178 km |
| 90th percentile | 3.0208 km |
| 95th percentile | 6.0810 km |
| 99th percentile | 17.9442 km |

The analysis identified two records with unusually large endpoint separations whose start coordinates fall outside the bounding box of the valid end coordinates. These records were retained in the engineered dataset for traceability and further investigation. They were not automatically classified as invalid solely because of their separation.

### 8.6 Feature Engineering Validation

The engineered dataset was validated against the cleaned dataset across all 16,113,835 records.

The validation covered:

- Correct extraction of date and time features.
- Correct weekday and weekend classification.
- Correct duration category assignment.
- Consistency of start and end coordinate availability flags.
- Correct calculation of endpoint separation.
- Absence of non-finite distance values.
- Preservation of the original record count.

All implemented validation checks passed:

| Validation check | Mismatches |
|---|---:|
| EventDate | 0 |
| EventYear | 0 |
| EventMonth | 0 |
| EventDay | 0 |
| EventHour | 0 |
| EventWeekday | 0 |
| EventWeekdayName | 0 |
| IsWeekend | 0 |
| DurationCategory | 0 |
| StartPointAvailable | 0 |
| EndPointAvailable | 0 |
| Endpoint separation validity | 0 |

A total of 12,710,154 records had valid endpoint distances. No non-finite distance values were found.

**Validation result: All implemented feature engineering checks passed.**

### 8.7 Output Files

The feature engineering pipeline generated its outputs under:

`data/processed/engineered_parquet/`

The directory contains:

- 334 engineered Parquet files.
- `feature_engineering_manifest.csv`, documenting the processing results.

Additional diagnostic outputs include:

- `endpoint_separation_extremes.csv`
- `start_coordinates_outside_end_extent.csv`

The engineered dataset is the input for the subsequent spatial and temporal analysis stages.

## 9. Spatial and Temporal Analysis

*To be completed.*

This section will document spatial aggregation, geographical hotspot investigation, event trajectories, temporal patterns, and historical comparisons.

## 10. Predictive Analytics

To be completed if implemented.

This section will describe the predictive or anomaly detection approach, model evaluation, limitations, and uncertainty.

## 11. Interactive Dashboard

To be completed after dashboard implementation.

This section will present the dashboard architecture, main components, interactive filters, visualizations, and analytical capabilities.

## 12. Limitations and Interpretation

The analysis is based on event-triggered telemetry rather than continuous GSM measurements. `EventValue` is treated as a numeric event value; its unit and exact physical meaning have not been independently confirmed (see decision D015).

Therefore, the results describe observed signal degradation events, not complete GSM coverage across all geographical areas.

Areas without recorded events must not automatically be classified as having healthy network coverage.

The absence of a device identifier also prevents reliable reconstruction of individual device trajectories from consecutive records.

These limitations will be explicitly communicated through the dashboard and its accompanying documentation.

## 13. Conclusion

To be completed after the implementation and evaluation of the complete project.

## 14. References

HAICK 2026 – Spatio-Temporal GSM Visualization Challenge, proposed by ATS.

Official competition page: https://www.kaggle.com/competitions/haick-2026-spatio-temporal-gsm-visualization/