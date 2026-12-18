# Project Decisions

# Project Decision Log – HAICK 2026

This document records the main technical and methodological decisions made during the development of the HAICK 2026 GSM Visualization Challenge project.

Each decision includes its context, rationale, and implications.

---

## D001 – Project Architecture

**Status:** Accepted

**Decision:** Organize the project into separate directories for data, source code, notebooks, dashboard development, tests, and documentation.

**Context:**

The project involves several stages of data processing and analysis. Keeping all scripts and outputs in a single directory would make the project difficult to maintain.

**Rationale:**

A modular structure provides:
- Separation of responsibilities.
- Easier maintenance.
- Reproducibility.
- Clear organization for collaborative development.

**Consequences:**

Processing scripts are stored in `src/`, analytical notebooks in `notebooks/`, dashboard components in `app/`, and documentation in `docs/`.

---

## D002 – Confidential Data Handling

**Status:** Accepted

**Decision:** Keep original, intermediate, and processed datasets outside the public Git repository.

**Context:**

The competition organizers indicated that the dataset is sensitive.

**Rationale:**

Publishing raw telemetry or derived event-level information could expose sensitive geographical and temporal information.

**Consequences:**

- `data/raw/` is excluded from Git.
- `data/interim/` is excluded from Git.
- `data/processed/` is excluded from Git.
- Public documentation must avoid exposing sensitive records.
- Demonstration data must respect the organizers' sharing restrictions.

---

## D003 – Individual CSV Processing

**Status:** Accepted

**Decision:** Process each CSV file independently rather than loading the entire dataset into memory.

**Context:**

The dataset consists of hundreds of CSV files and more than sixteen million records.

**Rationale:**

Individual file processing reduces peak memory consumption and allows failed files to be identified independently.

**Consequences:**

Each original CSV file is converted into its own Parquet file.

---

## D004 – Parquet as Intermediate Storage Format

**Status:** Accepted

**Decision:** Convert original CSV files into Parquet format during ingestion.

**Context:**

Repeatedly reading and parsing large CSV files would increase processing time.

**Rationale:**

Parquet provides columnar storage, compression, and efficient reading of selected columns.

**Consequences:**

Intermediate data is stored in `data/interim/raw_parquet/`.

Original CSV files remain unchanged and serve as the source of truth.

---

## D005 – Automatic CSV Delimiter Detection

**Status:** Accepted

**Decision:** Detect the delimiter of each CSV file independently.

**Context:**

The initial ingestion attempt revealed that the dataset contains both comma-separated and semicolon-separated files.

**Rationale:**

Using one fixed delimiter resulted in some files being interpreted as a single column.

Automatic detection prevents this parsing issue.

**Consequences:**

The ingestion script compares the number of commas and semicolons in the header to select the delimiter.

The successful ingestion identified:
- 184 comma-separated files.
- 150 semicolon-separated files.

---

## D006 – Preserve Original Values as Strings

**Status:** Accepted

**Decision:** Read CSV columns as strings during the initial ingestion stage.

**Context:**

The dataset contains dates, times, durations, and coordinates that may have inconsistent formats or missing values.

**Rationale:**

Premature type conversion could introduce errors, particularly for durations exceeding 24 hours and geographical coordinates stored as text.

**Consequences:**

Type conversion and validation are postponed to dedicated processing stages.

---

## D007 – Preserve Schema Variations

**Status:** Accepted

**Decision:** Retain the additional `EventType` column found in two CSV files.

**Context:**

The initial ingestion identified two schema layouts:
- Nine original attributes.
- Ten original attributes, including `EventType`.

**Rationale:**

Removing an additional attribute before understanding its meaning could result in information loss.

**Consequences:**

The schema variation will be investigated during data validation. No information is discarded during ingestion.

---

## D008 – No Assumption of Healthy Coverage from Missing Events

**Status:** Accepted

**Decision:** Never classify an area as having good GSM coverage solely because no degradation events were recorded there.

**Context:**

The dataset is event-triggered and records observations only when signal strength falls below 30%.

**Rationale:**

An area without events may have good coverage, insufficient fleet exposure, or no observations.

**Consequences:**

The dashboard must distinguish observed degradation from insufficient data and avoid presenting unobserved areas as confirmed healthy coverage.

---

## D009 – Do Not Reconstruct Device Trajectories Without Device Identifiers

**Status:** Accepted

**Decision:** Do not assume that consecutive event records belong to the same device.

**Context:**

The available schema does not contain a device identifier.

**Rationale:**

Connecting records based only on their timestamps or geographical proximity could create false trajectories.

**Consequences:**

Spatial segment analysis will be restricted to the start and end coordinates explicitly provided within each event.

---

## D010 – Preserve Missing Coordinate Information

**Status:** Accepted

**Decision:** Do not automatically discard events with missing start or end coordinates.

**Context:**

Some records may contain only one valid geographical endpoint.

**Rationale:**

A record with one valid endpoint can still contribute to event-level or temporal analysis.

**Consequences:**

Coordinate completeness will be assessed during validation. Records with partial geographical information will be handled according to the needs of each analysis rather than removed indiscriminately.

---

## D011 – Handle Event Duration Independently of Time of Day

**Status:** Accepted

**Decision:** Treat `TotalDuration` as elapsed time rather than a conventional time-of-day value.

**Context:**

Some events may last longer than 24 hours.

**Rationale:**

Parsing a duration using a time-of-day format can produce incorrect results when the hour component exceeds 23.

**Consequences:**

Duration conversion will use a method capable of representing multi-day elapsed time, and the original value will be preserved for traceability.

---

## D012 – Preserve Events with Partial Coordinates

**Status:** Accepted

**Decision:** Do not automatically remove records with missing starting or ending coordinates.

**Context:**

Initial validation identified missing starting coordinates in 21.12% of records and missing ending coordinates in 0.105%.

**Rationale:**

An event may still contain useful temporal information or one valid geographical endpoint despite incomplete coordinates.

**Consequences:**

Events will be classified according to coordinate completeness. Spatial and temporal analyses will apply different eligibility rules.

---

## D013 – Separate Missing-Value Validation from Value Validity

**Status:** Accepted

**Decision:** Treat missing-value analysis as an initial validation step, not proof that all remaining values are valid.

**Context:**

The first validation script identified null values and empty strings but did not examine coordinate ranges, date consistency, or duration validity.

**Rationale:**

A non-missing value may still contain malformed coordinates, invalid dates, or inconsistent durations.

**Consequences:**

Additional semantic validation will be performed before cleaning and analytical transformations.

---

## D014 – Data Cleaning and Invalid Record Handling

**Status:** Accepted

**Decision:** Apply conservative, traceable cleaning rules and preserve the original ingested values in source columns.

**Context:**

Detailed validation covered 16,113,835 records. It found 21.12% missing start coordinates, 0.105% missing end coordinates, 106 invalid end timestamps, 3 negative intervals, 107 missing durations, 884 exact duplicates within 40 batches, and 51 durations exceeding 24 hours.

**Rules:**

1. **String normalization:** Trim leading and trailing whitespace. Convert empty strings to missing values. Do not alter original text fields.
2. **Missing values:** Preserve missing values for analysis. An analysis may require complete fields, but cleaning must not delete an otherwise valid record merely because one field is missing.
3. **Coordinates:** Parse `longitude , latitude` strictly. Set malformed or out-of-range endpoints to missing; keep records with one valid endpoint. Use both endpoints only for origin-destination analysis.
4. **Valid ranges:** Longitude must be in `[-180, 180]` and latitude in `[-90, 90]`. Coordinates outside these ranges are invalid and must not be clipped or reconstructed.
5. **Start and end timestamps:** Construct timestamps from date and time fields using day-first parsing with `DD/MM/YYYY` and `HH:MM:SS` as the primary format. Invalid combinations remain missing and are reported.
6. **Chronological consistency:** Add a negative-interval flag when end timestamp is earlier than start timestamp. Do not reverse or repair timestamps without evidence.
7. **Durations:** Parse `HH:MM:SS` with support for hours greater than 23. Missing or malformed durations remain missing; do not treat malformed values as zero.
8. **Duration consistency:** Compare the duration with elapsed start-to-end time with a one-second tolerance. Add a mismatch flag instead of overwriting the reported duration.
9. **Long durations:** Preserve durations above 24 hours. They are valid elapsed durations, not malformed time-of-day values.
10. **Duplicates:** Add exact-record duplicate flags/counts. Do not globally remove duplicates without confirming whether repeated records represent repeated observations or distinct events.
11. **EventType:** Preserve the field when present and normalize missing values consistently. The only observed value is `Detail`, in 126,735 records across two files.
12. **Quality flags:** Emit completeness and validity flags for coordinates, timestamps, durations, intervals, and duplicates so downstream analyses can filter explicitly and remain reproducible.

**Rationale:**

The data is highly complete and semantically consistent. Conservative cleaning avoids inventing values, protects partially usable records, and makes exclusions auditable.

**Consequences:**

Cleaning produces a normalized analytical table with derived, non-destructive quality flags. Spatial, temporal, duration, and record-level analyses will apply their own eligibility criteria instead of sharing an implicit row-removal policy.

---

## D015 – Interpretation of EventValue

**Status:** Accepted

**Decision:** Treat `EventValue` as a numeric, discrete observed value with range 0-29 in this stage of analysis. Do not assign it a confirmed unit or label such as signal-strength percentage without separate metadata or specification evidence.

**Context:**

Detailed EDA found 16,113,728 numeric records, 107 missing records, 30 distinct integer values, and a maximum of 29. The project context describes events occurring when GSM signal falls below 30%, but the available schema and project documentation do not explicitly define `EventValue` as signal strength.

**Rationale:**

The observed scale is consistent with the challenge threshold, but consistency alone does not prove an exact unit or semantic definition.

**Consequences:**

Step 9 reports numeric summaries and distributions without calling `EventValue` signal strength. Future spatial or predictive stages may use its numeric role only when the unit is confirmed.

---

## Future Decisions

The following topics will be documented when the corresponding stages are implemented:

- Timestamp edge cases beyond the observed formats and midnight transitions.
- GPS anomaly rules beyond range validation.
- Spatial aggregation method and H3 resolution.
- Temporal aggregation intervals.
- Event persistence classification.
- Dashboard architecture and visualization selection.
- Predictive model selection and evaluation.
- Anomaly detection methodology.
- Data sparsity and uncertainty communication.


## D016 – Coordinate Eligibility by Analysis

**Status:** Accepted

**Decision:** Apply coordinate eligibility rules according to the analytical task rather than deleting all records with incomplete coordinates.

**Context:** Step 11 found 12,710,154 records with both endpoints valid (78.8773%), 393 with only a valid start, 3,386,708 with only a valid end, and 16,580 with neither endpoint valid.

**Rationale:** Records with one valid endpoint remain useful for endpoint-specific or temporal analysis. Origin-destination analysis requires both endpoints.

**Consequences:** Use both-valid records for analyses requiring a start/end pair; use the relevant valid endpoint for endpoint-specific analysis; retain all records for temporal analysis. Identical endpoints must not be interpreted as proof of a stationary device.

---

## D017 – EventValue Numeric Normalization and Semantics

**Status:** Accepted

**Decision:** Use `EventValueNumeric` for numeric summaries and frequency analysis. Continue to describe it as a numeric event value rather than confirmed signal strength until its unit and meaning are established by authoritative metadata.

**Context:** The normalized analysis found 16,113,728 valid numeric values, 107 missing or invalid values, and 30 distinct values from 0 to 29. Textual representations such as `29.0` and `29.00` are consolidated into one numeric category.

**Rationale:** Numeric normalization avoids splitting equivalent values because of formatting differences. The observed range is consistent with the challenge context but does not independently prove the variable's unit.

**Consequences:** Use `eda_event_value_frequency_normalized.csv` as the authoritative EDA frequency table. Preserve the semantic caution recorded in D015.

---

## D018 – Temporal Gaps and Observed-Date Aggregation

**Status:** Accepted

**Decision:** Distinguish dates with recorded events from dates absent in the available reporting history. Do not interpret missing dates or months as zero GSM degradation or healthy coverage.

**Context:** All 16,113,835 start timestamps are valid, but the observed date range (2023-03-01 through 2024-03-30) contains reporting gaps. The daily aggregation contains 334 observed dates.

**Rationale:** The event dataset does not independently provide continuous fleet traversal or observation exposure.

**Consequences:** Temporal summaries describe recorded events. The existing rolling average is a seven-observed-day rolling mean, not necessarily a seven-calendar-day rolling mean. Any future calendar reindexing must label inserted zero counts as no recorded events, not no degradation.

---

## D019 – Preserve Duration Outliers

**Status:** Accepted

**Decision:** Retain valid long-duration records and report statistical outliers without automatically deleting or correcting them.

**Context:** Step 10 found 1,281,647 IQR outlier records, 51 durations above 24 hours, and 14 durations above 7 days. No malformed duration values were found among the parsed records.

**Rationale:** Statistical extremeness does not establish data error. Durations may legitimately exceed 24 hours because `TotalDuration` represents elapsed time.

**Consequences:** Keep duration values unchanged, expose quality flags, and investigate extreme cases only with domain evidence. Use the documented duration categories and the regenerated category table for reporting.

---

### D020 — Derived Temporal Features

**Decision:** Generate calendar-based temporal features from `EventStartTimestamp`, including event date, year, month, day, hour, weekday, weekday name, and weekend indicator.

**Rationale:** These features support temporal aggregation, visualization, and subsequent analysis without repeatedly parsing the original timestamps.

### D021 — Duration Categories

**Decision:** Categorize valid non-negative durations using the following intervals:

- Under 1 minute
- 1–5 minutes
- 5–15 minutes
- 15–60 minutes
- 1–24 hours
- Over 24 hours

Invalid durations and negative timestamp intervals remain unclassified.

**Rationale:** Duration categories make event-duration distributions easier to interpret while preserving the original duration values.

### D022 — Endpoint Separation

**Decision:** Calculate the Haversine distance between valid start and end coordinates and store it as `EndpointSeparationKm`.

**Rationale:** This provides a geographic separation measure for events with two valid endpoints. It must not be interpreted as actual vehicle travel distance or reconstructed device movement.

### D023 — Preserve Extreme Spatial Separations

**Decision:** Retain all calculated endpoint separations, including extreme values, in the engineered dataset.

**Rationale:** The two largest observed spatial anomalies require further investigation. Both records pass basic coordinate-range validation, but their geographic separation is unusually large. They will be flagged for analytical review rather than automatically removed.

### D024 — Feature Engineering Validation

**Decision:** Validate all derived features against their source columns and formulas before accepting the engineered dataset.

**Result:** All 16,113,835 records passed the implemented validation checks with zero temporal, duration-category, or coordinate-availability mismatches. All 12,710,154 valid endpoint pairs had finite calculated separation values.