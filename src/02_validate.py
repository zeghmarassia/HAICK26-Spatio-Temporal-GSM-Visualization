
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

PARQUET_DIR = Path("data/interim/raw_parquet")
OUTPUT_DIR = Path("data/interim")

BATCH_SIZE = 100_000

parquet_files = sorted(PARQUET_DIR.glob("*.parquet"))

if not parquet_files:
    raise FileNotFoundError("No Parquet files found.")

quality = {}
file_summary = []

print(f"Scanning {len(parquet_files)} Parquet files...")

for index, path in enumerate(parquet_files, start=1):

    parquet_file = pq.ParquetFile(path)

    file_rows = parquet_file.metadata.num_rows
    file_columns = parquet_file.schema.names

    file_summary.append({
        "parquet_file": path.name,
        "rows": file_rows,
        "columns": len(file_columns)
    })

    for column in file_columns:

        if column not in quality:
            quality[column] = {
                "files_present": 0,
                "total_rows": 0,
                "missing_values": 0,
                "empty_strings": 0
            }

        quality[column]["files_present"] += 1
        quality[column]["total_rows"] += file_rows

    for batch in parquet_file.iter_batches(batch_size=BATCH_SIZE):

        df = batch.to_pandas()

        for column in df.columns:

            missing = int(df[column].isna().sum())

            if pd.api.types.is_string_dtype(df[column]):
                empty = int(
                    df[column]
                    .str.strip()
                    .eq("")
                    .fillna(False)
                    .sum()
                )
            else:
                empty = 0

            quality[column]["missing_values"] += missing
            quality[column]["empty_strings"] += empty

    if index % 25 == 0:
        print(f"Processed {index}/{len(parquet_files)} files.")

# Build column quality report
quality_rows = []

for column, stats in quality.items():

    total = stats["total_rows"]
    missing = stats["missing_values"]
    empty = stats["empty_strings"]

    quality_rows.append({
        "column": column,
        "files_present": stats["files_present"],
        "total_rows": total,
        "missing_values": missing,
        "missing_pct": round(missing / total * 100, 3) if total else 0,
        "empty_strings": empty,
        "empty_pct": round(empty / total * 100, 3) if total else 0
    })

quality_df = pd.DataFrame(quality_rows)

quality_df.to_csv(
    OUTPUT_DIR / "column_quality_report.csv",
    index=False
)

# Build file summary
file_summary_df = pd.DataFrame(file_summary)

file_summary_df.to_csv(
    OUTPUT_DIR / "parquet_file_summary.csv",
    index=False
)

print("\n========== VALIDATION SUMMARY ==========")
print("Parquet files:", len(parquet_files))
print("Total rows:", file_summary_df["rows"].sum())

print("\nColumn quality:")
print(quality_df.to_string(index=False))

print("\nReports saved:")
print(OUTPUT_DIR / "column_quality_report.csv")
print(OUTPUT_DIR / "parquet_file_summary.csv")
