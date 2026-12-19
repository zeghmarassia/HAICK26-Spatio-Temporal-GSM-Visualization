# HAICK 2026 – Spatio-Temporal GSM Visualization Challenge

**Proposed by:** ATS  
**Challenge:** HAICK 2026 – Spatio-Temporal GSM Visualization Challenge

## 1. Project Overview

This project aims to develop an interactive analytical dashboard for visualizing and understanding GSM signal degradation events using fleet GPS and GSM telemetry data.

The challenge focuses on identifying geographical areas and time periods where GSM signal strength drops below 30%, while avoiding misleading conclusions caused by incomplete data collection.

The dashboard is designed to help telecom operators:

- Identify geographical GSM dead zones.
- Analyze when signal degradation occurs and how long it lasts.
- Detect recurring patterns and persistent network problems.
- Distinguish poor network coverage from areas where no vehicles collected data.
- Explore historical events across different geographical and temporal scales.
- Predict future weak-signal hotspots using AI/ML techniques (bonus objective).

## 2. Important Data Considerations

The dataset is based on event-triggered telemetry: a record is generated when the GSM signal drops below the 30% threshold.

This collection mechanism introduces an important limitation:

**The absence of recorded events does not necessarily indicate good GSM coverage.**

An area without recorded events could represent:
- An area with good GSM coverage.
- An area that was not visited by any fleet vehicle.
- An area with insufficient data collection.

Consequently, the project avoids interpreting missing observations as evidence of healthy network coverage.

Other considerations include:

- Each record represents a signal degradation event with a start and end time.
- Events may contain start and end geographical coordinates.
- Some records may have missing coordinates.
- Event durations may exceed 24 hours.
- Consecutive events cannot automatically be assumed to belong to the same device because no device identifier is provided.

These limitations are considered throughout the data processing and analytical stages.

## 3. Data Confidentiality

The dataset contains sensitive telemetry information and is therefore treated as confidential.

For this reason:

- Raw CSV files are not included in the public repository.
- Intermediate and processed datasets are kept locally.
- Real GPS coordinates and identifiable event-level information are not published.
- Public demonstrations and documentation must respect the organizers' data-sharing restrictions.

The dataset must be obtained through the authorized competition channel.

## 4. Technology Stack

The project uses the following technologies:

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Pandas | Data manipulation and processing |
| NumPy | Numerical operations |
| PyArrow | Parquet storage and efficient data processing |
| GeoPandas | Geospatial analysis (planned) |
| H3 | Spatial aggregation (planned) |
| Plotly | Interactive visualizations |
| Streamlit | Dashboard application and navigation |
| Scikit-learn | DBSCAN spatial clustering; predictive modeling remains planned |

## 5. Project Structure

```text
HAICK26-Spatio-Temporal-GSM-Visualization/
│
├── README.md
├── requirements.txt
├── .gitignore
│
├── data/
│   ├── raw/                 # Original CSV files (private)
│   ├── interim/
│   │   └── raw_parquet/     # Ingested Parquet files (private)
│   └── processed/
│       ├── cleaned_parquet/ # Cleaned Parquet files (private)
│       ├── engineered_parquet/ # Feature-engineered Parquet files (private)
│       └── dashboard_aggregates/ # Precomputed dashboard datasets
│
├── src/
│   ├── 01_ingest.py         # CSV ingestion and Parquet conversion
│   ├── 02_validate.py
│   ├── 02_validate_details.py
│   ├── 03_clean_data.py
│   ├── 03_feature_engineering.py
│   ├── 04_spatial_analysis.py  # DBSCAN baseline and sensitivity
│   ├── 05_temporal_analysis.py  # Spatial-temporal Steps 19–22
│   ├── 06_predictive_model.py
│   ├── 07_eda_steps_11_13.py
│   ├── 08_project_consolidation.py # Step 23 verified findings and inventory
│   └── 09_dashboard_data_preparation.py # Step 24 dashboard aggregates
│
├── notebooks/
│   ├── 01_exploratory_data_analysis.ipynb
│   └── notebook4e1d242e80.ipynb # Kaggle analysis history; sanitize before publishing
│
├── app/
│   ├── dashboard.py
│   ├── components/
│   │   └── layout.py
│   ├── pages/
│   │   ├── executive_overview.py
│   │   ├── spatial_intelligence.py
│   │   ├── historical_explorer.py
│   │   ├── data_reliability.py
│   │   └── event_explorer.py
│   └── utils/
│       ├── config.py
│       └── data_loader.py
│
├── tests/
│   ├── test_datetime.py
│   ├── test_duration.py
│   ├── test_coordinates.py
│   ├── test_feature_engineering.py
│   ├── test_eda_steps_11_13.py
│   ├── test_spatial_dbscan.py
│   ├── test_spatial_temporal_analysis.py
│   ├── test_project_consolidation.py
│   ├── test_dashboard_data_preparation.py
│   └── test_dashboard_foundation.py
│
└── docs/
    ├── REPORT.md
    ├── FINDINGS.md
    ├── decisions.md
    ├── figures/
    └── tables/
```

Some directories and files are reserved for subsequent development stages.

## 6. Installation and Setup

### Prerequisites

- Python 3.10 or later.
- pip package manager.
- The authorized competition dataset.

### Clone the repository

```bash
git clone <REPOSITORY_URL>
cd HAICK26-Spatio-Temporal-GSM-Visualization
```

### Create a virtual environment

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install dependencies

Install the project dependencies:

```bash
pip install -r requirements.txt
```

## 7. Dataset Setup

Place the authorized CSV dataset inside:

```text
data/raw/
```

The ingestion script supports nested directories, so the original folder organization can be preserved.

Example:

```text
data/
└── raw/
    ├── March 2023/
    │   ├── file1.csv
    │   └── file2.csv
    ├── April 2023/
    ├── ...
    └── March 2024/
```

The dataset is not included in this repository because of its confidentiality restrictions.

## 8. Data Ingestion

### Objective

The first processing stage consists of importing the original CSV files and converting them into Parquet format.

Parquet was selected because it provides efficient columnar storage and is suitable for processing large datasets.

### Challenges addressed

The original CSV files do not all use the same delimiter.

During ingestion, the following variations were identified:

- Comma-separated CSV files.
- Semicolon-separated CSV files.
- Files with different column layouts.

The ingestion script automatically detects the delimiter from each file's header and processes the files individually.

It also:

- Preserves original values as strings.
- Handles UTF-8 BOM encoding.
- Records the source filename for traceability.
- Reports failed files.
- Generates an inventory of the ingested files.
- Converts each CSV file into an individual Parquet file.

### Execute ingestion

From the project root:

```bash
python src/01_ingest.py
```

### Generated outputs

After successful execution:

```text
data/
└── interim/
    ├── raw_parquet/
    │   ├── 00000.parquet
    │   ├── 00001.parquet
    │   ├── 00002.parquet
    │   └── ...
    │
    └── file_inventory.csv
```

**`raw_parquet/`**

Contains the Parquet versions of the original CSV files.

**`file_inventory.csv`**

Contains information about each source file, including:
- Source filename.
- Number of rows.
- Original file size.
- Detected delimiter.
- Number of columns.
- Processing status.
- Corresponding Parquet filename.

## 9. Current Project Progress

The following table summarizes the implementation status.

| Stage | Status |
|---|---|
| Project structure | Completed |
| Dataset organization | Completed |
| CSV ingestion | Completed |
| Automatic delimiter detection | Completed |
| Parquet conversion | Completed |
| File inventory generation | Completed |
| Data quality validation | Completed; full cleaned-data scan reconciles to 16,113,835 records |
| Exploratory Data Analysis | Steps 8–13 implemented; 22 EDA figures and 9 coordinate/temporal tables are available |
| Data cleaning | Completed; all 334 files and 16,113,835 rows preserved |
| Feature engineering | Completed; 334 engineered files and all 12 features validated |
| Spatial analysis | Steps 14–18 complete; DBSCAN baseline and sensitivity outputs validated |
| Temporal analysis | Steps 19–22 complete; 24 aggregate CSV tables and 16 figures validated |
| Predictive analytics | Pending |
| Interactive dashboard | Completed; Executive Overview, Spatial Intelligence, Historical Explorer, Data Reliability, and Event Explorer are implemented with validated prepared-dataset loading |
| Final documentation | Step 23 complete; 31 key metrics, 17 analysis-summary rows, 44 tables and 43 figures inventoried |

## 10. Finalization and Reproduction

The required analysis and dashboard stages are complete. Remaining work is
limited to optional predictive enhancement and public-release preparation:

1. Optional: develop and validate the predictive weak-signal hotspot model.
2. Sanitize the historical Kaggle notebook.
3. Review all public artifacts for data-sharing and privacy compliance.
4. Run the complete test suite before publication.

### Reproduce spatial-temporal Steps 19–22

After feature engineering and spatial Steps 14–18 have completed, run:

```bash
python src/05_temporal_analysis.py
```

The script scans engineered Parquet in 100,000-row batches, reconciles the
high-cell endpoint totals and source-file/date counts, and writes aggregate
tables to `docs/tables/` and figures to `docs/figures/`. A complete validated
rerun leaves existing outputs unchanged; partial table sets are not silently
overwritten.

### Reproduce Step 23 consolidation

After the analysis tables and figures are current, run:

```bash
python src/08_project_consolidation.py
```

This validates the existing aggregate evidence and creates `docs/FINDINGS.md`
plus the key-metrics, analysis-summary, and artifact-inventory CSVs. The
inventory records 44 CSV tables and 43 figures; it excludes its own CSV to
avoid recursive self-inventory. A validated rerun does not rewrite outputs.

### Prepare dashboard datasets (Step 24)

After feature engineering and the existing spatial-temporal aggregates are
available, run:

```bash
python src/09_dashboard_data_preparation.py
```

The script scans engineered Parquet in bounded batches and writes spatial-cell,
daily/hourly interval, `EventValue`, coordinate-quality, and validation outputs
under `data/processed/dashboard_aggregates/`. It uses the existing 0.1-degree
grid, preserves long recorded durations, and distinguishes event starts from
valid interval overlap. It prepares data for the Streamlit interface but does
not implement dashboard visualizations. Review the
competition's data-sharing rules before publishing the derived spatial tables.
The output directory is validated before publication, and a complete rerun
validates existing outputs without rewriting them.

### Run the dashboard

From the project root, start the Streamlit app with:

```bash
streamlit run app/dashboard.py
```

The dashboard provides:

- A wide-page Streamlit shell with shared visual layout.
- Sidebar navigation for Executive Overview, Spatial Intelligence,
  Historical Explorer, Data Reliability, and Event Explorer.
- Interactive spatial, temporal, reliability, and event-level views.
- Cached loading for the prepared CSV and Parquet aggregates.
- Aggregate-specific column validation and clear missing-data errors.
- Repository-relative path resolution for dashboard datasets.
- Explicit safeguards for event-triggered observation gaps and non-unique
  outage interpretation.

Run the focused foundation tests with:

```bash
python -m unittest tests.test_dashboard_foundation
```

## 11. Methodological Principle

A central principle of this project is to distinguish between **observed GSM degradation** and **absence of observations**.

The dashboard will communicate the limitations of event-triggered data collection and avoid claiming that areas without recorded events necessarily have good GSM coverage.

All geographical and temporal conclusions will be based on the available observations and their associated limitations.

---

**HAICK 2026 – GSM Visualization Challenge**  
*Turning fleet telemetry into meaningful spatio-temporal network intelligence.*