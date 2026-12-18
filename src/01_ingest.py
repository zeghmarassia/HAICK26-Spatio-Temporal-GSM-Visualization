
from pathlib import Path
from collections import Counter

import pandas as pd

RAW_DIR = Path("data/raw")
OUTPUT_DIR = Path("data/interim/raw_parquet")
INVENTORY_PATH = Path("data/interim/file_inventory.csv")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

csv_files = sorted(RAW_DIR.rglob("*.csv"))

print(f"Discovered {len(csv_files)} CSV files.")

if not csv_files:
    print(f"No CSV files found in: {RAW_DIR.resolve()}")
    raise SystemExit(1)

inventory = []
header_counter = Counter()
delimiter_counter = Counter()
errors = []

for index, path in enumerate(csv_files):

    try:
        # Detect delimiter from the header
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            header = file.readline()

        delimiter = ";" if header.count(";") > header.count(",") else ","

        # Read the CSV using its detected delimiter
        df = pd.read_csv(
            path,
            sep=delimiter,
            encoding="utf-8-sig",
            dtype="string",
            on_bad_lines="error"
        )

        header_counter[tuple(df.columns)] += 1
        delimiter_counter[delimiter] += 1

        relative_path = str(path.relative_to(RAW_DIR))

        df["source_file"] = relative_path

        output_path = OUTPUT_DIR / f"{index:05d}.parquet"

        df.to_parquet(
            output_path,
            index=False,
            compression="snappy"
        )

        inventory.append({
            "source_file": relative_path,
            "rows": len(df),
            "size_bytes": path.stat().st_size,
            "delimiter": delimiter,
            "columns": len(df.columns) - 1,
            "status": "success",
            "parquet_file": str(output_path)
        })

    except Exception as exc:

        errors.append({
            "source_file": str(path),
            "error": str(exc)
        })

        inventory.append({
            "source_file": str(path.relative_to(RAW_DIR)),
            "rows": None,
            "size_bytes": path.stat().st_size,
            "delimiter": None,
            "columns": None,
            "status": "failed",
            "parquet_file": None
        })

inventory_df = pd.DataFrame(inventory)

inventory_df.to_csv(INVENTORY_PATH, index=False)

print("\n========== INGESTION SUMMARY ==========")
print("Discovered files:", len(csv_files))
print("Successful files:", (inventory_df["status"] == "success").sum())
print("Failed files:", len(errors))
print("Total rows:", inventory_df["rows"].sum())

print("\nDelimiter distribution:")
for delimiter, count in delimiter_counter.items():
    print(f"{repr(delimiter)}: {count} files")

print("\nHeader layouts:")
for columns, count in header_counter.items():
    print(f"{count} files: {columns}")

if errors:
    print("\nFailed files:")
    for error in errors:
        print(error)

print("\nInventory saved to:", INVENTORY_PATH)
print("Parquet files saved to:", OUTPUT_DIR)
