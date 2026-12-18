"# HAICK26-Spatio-Temporal-GSM-Visualization" 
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
| Plotly | Interactive visualizations (planned) |
| Streamlit | Dashboard development (planned) |
| Scikit-learn | Machine learning and anomaly detection (planned) |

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
│   ├── interim/             # Intermediate data and reports (private)
│   └── processed/           # Dashboard-ready datasets (private)
│
├── src/
│   ├── 01_ingest.py         # CSV ingestion and Parquet conversion
│   ├── 02_validate.py       # Data quality validation (next stage)
│   ├── 03_feature_engineering.py
│   ├── 04_spatial_analysis.py
│   ├── 05_temporal_analysis.py
│   └── 06_predictive_model.py
│
├── notebooks/
│   └── 01_exploratory_data_analysis.ipynb
│
├── app/
│   ├── dashboard.py
│   ├── components/
│   └── utils/
│
├── tests/
│   ├── test_datetime.py
│   ├── test_duration.py
│   └── test_coordinates.py
│
└── docs/
    ├── REPORT.md
    ├── decisions.md
    └── figures/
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

For the current ingestion stage:

```bash
pip install pandas pyarrow
```

Alternatively, install all project dependencies when the requirements file has been completed:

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
| Data quality validation | Pending |
| Exploratory Data Analysis | Pending |
| Data cleaning | Pending |
| Feature engineering | Pending |
| Spatial analysis | Pending |
| Temporal analysis | Pending |
| Predictive analytics | Pending |
| Interactive dashboard | Pending |
| Final documentation | Pending |

## 10. Next Development Steps

The next stages will follow this pipeline:

1. **Data Validation:** Identify missing values, inconsistent schemas, invalid coordinates, and other data quality issues.
2. **Exploratory Data Analysis:** Examine event distributions, temporal patterns, geographical distributions, and data collection limitations.
3. **Data Cleaning:** Handle invalid records and missing values while preserving meaningful observations.
4. **Feature Engineering:** Extract useful temporal, spatial, and event-related features.
5. **Spatial Analysis:** Aggregate events geographically and identify recurring GSM degradation areas.
6. **Temporal Analysis:** Investigate hourly, daily, monthly, and historical event patterns.
7. **Predictive Analytics:** Explore hotspot prediction and anomaly detection as a bonus objective.
8. **Dashboard Development:** Integrate the analyses into an interactive visualization platform.

## 11. Methodological Principle

A central principle of this project is to distinguish between **observed GSM degradation** and **absence of observations**.

The dashboard will communicate the limitations of event-triggered data collection and avoid claiming that areas without recorded events necessarily have good GSM coverage.

All geographical and temporal conclusions will be based on the available observations and their associated limitations.

---

**HAICK 2026 – GSM Visualization Challenge**  
*Turning fleet telemetry into meaningful spatio-temporal network intelligence.*