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

*To be completed after the validation stage.*

This section will document the statistical and visual exploration of the dataset, including geographical distributions, temporal patterns, event durations, and data completeness.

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

*To be completed.*

This section will document spatial aggregation, geographical hotspot investigation, event trajectories, temporal patterns, and historical comparisons.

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