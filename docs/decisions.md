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

## D025 – Geographic Grid Aggregation

**Status:** Accepted

**Decision:** Aggregate valid start and end coordinates independently into a regular 0.1-degree longitude/latitude grid for the initial geographic distribution analysis. Use the same geographic extent for both endpoint types.

**Context:**

The engineered dataset contains 12,710,547 valid start coordinates and 16,096,862 valid end coordinates. Plotting every coordinate individually would create substantial overplotting and unnecessary rendering cost.

**Rationale:**

Grid aggregation provides a reproducible summary of endpoint-observation density while keeping start and end distributions separate. A 0.1-degree grid provides a useful exploratory level of geographic detail for the initial overview.

**Consequences:**

- Aggregate coordinates in batches from the engineered Parquet dataset.
- Treat the grid as angular, not equal-area; cell ground area varies with latitude.
- Preserve the two valid start coordinates outside the selected map extent in the engineered data, while excluding them only from this specific map aggregation.
- Interpret cell values as endpoint observations, not unique event counts.
- Do not infer good GSM coverage from cells with low or zero event counts.

---

## D026 – High-Concentration Cell Identification

**Status:** Accepted

**Decision:** Use the 99th-percentile combined endpoint-observation count as an exploratory criterion for identifying high-concentration grid cells. Rank non-empty cells by the sum of their start- and end-coordinate observation counts and select the top 1% (rounded up) for focused visualization.

**Context:**

The 0.1-degree grid contains 4,034 non-empty cells. The 99th-percentile threshold is 168,110.62, identifying 41 cells. These cells contain 13,660,576 combined endpoint observations, approximately 47.4% of the 28,807,407 endpoint observations represented in the grid.

**Rationale:**

A percentile-based exploratory threshold highlights the most concentrated cells without requiring an arbitrary fixed event-count threshold.

**Consequences:**

- Refer to the selected cells as *high-concentration cells*, not statistically significant or confirmed GSM coverage hotspots.
- Report the threshold and number of selected cells alongside visualizations.
- Treat the combined count as endpoint observations; an event can contribute both a start and an end observation.
- Do not interpret high counts as proof of poor coverage because fleet exposure and observation frequency also affect event density.

---

## D027 – Start/End Coordinate Comparison

**Status:** Accepted

**Decision:** Compare start- and end-coordinate observation counts separately within the high-concentration grid cells. Use a shared logarithmic color scale for the two maps and report the end-minus-start difference and end-to-start ratio for ranked cells.

**Context:**

All ten highest-ranked cells have more end-coordinate observations than start-coordinate observations. In the highest-ranked cell, centered at longitude 3.05° and latitude 36.75°, there are 817,692 start observations and 965,223 end observations, a difference of 147,531 and an end-to-start ratio of approximately 1.180.

**Rationale:**

Separate endpoint counts preserve the distinction between event starts and ends and reveal spatial differences that would be hidden by a combined count alone. A shared color scale supports visual comparison.

**Consequences:**

- Retain separate start and end counts in aggregated tables and maps.
- Treat differences as descriptive spatial distributions, not directional movement or vehicle trajectories.
- Do not infer a causal network effect from endpoint-count differences.
- Preserve the limitation that device identifiers and continuous trajectories are unavailable.

---

### D028 — DBSCAN Parameter Sensitivity

**Status:** Accepted

DBSCAN was applied to the 41 high-concentration grid cells identified during spatial analysis. The Haversine distance metric was used with a minimum sample count of 2.

Four distance radii were evaluated: 10 km, 15 km, 20 km, and 25 km.

The analysis identified:
- 10 km: 4 clusters, 12 clustered cells, 29 noise cells.
- 15 km: 3 clusters, 14 clustered cells, 27 noise cells.
- 20 km: 3 clusters, 15 clustered cells, 26 noise cells.
- 25 km: 3 clusters, 16 clustered cells, 25 noise cells.

The three-cluster structure remained consistent across the 15–25 km configurations. The 10 km configuration produced additional fragmentation.

A 15 km radius with `min_samples = 2` was retained as the baseline exploratory configuration.

**Limitations:** Clustering applies only to the selected high-concentration grid cells, not all individual GSM events. The results depend on the selected grid resolution, concentration threshold, distance radius, and minimum sample count. Noise cells should not be interpreted as areas without GSM events or coverage problems.

---

### D029 — Temporal Analysis of High-Concentration Areas

**Status:** Accepted

Temporal analysis was performed on the 41 high-concentration spatial grid cells identified during Step 15.

The analysis used the engineered Parquet dataset and the same 0.1° grid boundaries and binning conventions established in Step 14.

Start and end endpoint observations were aggregated separately by date and grid cell. The cells were also associated with the baseline DBSCAN assignments using a 15 km radius.

Validation confirmed exact reconciliation:
- Expected and aggregated start observations: 6,152,041.
- Expected and aggregated end observations: 7,508,535.
- Both reconciliation differences: zero.

The analysis covered 334 observed dates between 1 March 2023 and 30 March 2024.

March 2023 recorded the highest monthly endpoint activity (1,420,900 observations). The highest observed daily activity occurred on 21 March 2023 (67,255 observations).

**Limitations:** These figures represent endpoint observations, not unique events or continuous measurements of network coverage. October and November 2023 are absent from the available observations. Missing observation periods must not be interpreted as zero activity or evidence of good coverage.

---

### D030 — Temporal Distribution by Hour, Weekday, and Spatial Cluster
- Hourly and weekday patterns are based on event start timestamps.
- Start and end endpoint observations are counted separately.
- The 41 high-concentration cells are grouped using the 15 km DBSCAN assignments.
- The 27 unclustered cells are retained as a separate noise group.
- Cluster comparisons use within-cluster percentages.
- Weekday totals are descriptive and must not be interpreted as normalized weekly activity because observed dates are uneven.

---

### D031 — Weekday Activity Anomaly Interpretation

**Status:** Accepted

**Context:** Observed-date-normalized temporal analysis identified substantially lower GSM event counts on Fridays and Saturdays.

**Evidence:**
- Friday averages 8,145 events per observed date, compared with 63,746 on Tuesday.
- Saturday averages 22,596 events per observed date.
- The anomaly is present across the complete dataset and the 41 high-concentration cells.
- It persists across all observed months.
- All 334 source files correspond to exactly one observed date, with one source file per date.
- Full event and high-cell endpoint aggregation checks reconcile exactly.

**Decision:** Treat the weekday variation as a recurring characteristic of the collected dataset. Do not interpret reduced event counts as evidence of improved GSM coverage or attribute the pattern to a specific operational cause without additional fleet, collection, or reporting metadata.

**Consequences:** Weekday comparisons must account for observed-date counts. The dashboard and report should explicitly communicate this limitation.

---

## Future Decisions

The following topics will be documented when the corresponding stages are implemented:

- Timestamp edge cases beyond the observed formats and midnight transitions.
- GPS anomaly rules beyond range validation.
- Temporal aggregation intervals.
- Event persistence classification.
- Dashboard architecture and visualization selection.
- Predictive model selection and evaluation.
- Anomaly detection methodology.
- Data sparsity and uncertainty communication.
