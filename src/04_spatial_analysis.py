"""Cluster high-concentration spatial cells and assess DBSCAN sensitivity."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN


PROJECT_DIR = Path(__file__).resolve().parents[1]
TABLES_DIR = PROJECT_DIR / "docs" / "tables"
FIGURES_DIR = PROJECT_DIR / "docs" / "figures"
INPUT_FILE = TABLES_DIR / "spatial_high_concentration_cells.csv"

EARTH_RADIUS_KM = 6371.0088
BASELINE_EPS_KM = 15
EPS_VALUES_KM = (10, 15, 20, 25)
MIN_SAMPLES = 2
EXPECTED_CELLS = 41

BASELINE_TABLES = (
    "spatial_dbscan_cell_assignments.csv",
    "spatial_dbscan_cluster_summary.csv",
)
SENSITIVITY_TABLES = (
    "spatial_dbscan_sensitivity_comparison.csv",
    "spatial_dbscan_sensitivity_cluster_summary.csv",
    "spatial_dbscan_sensitivity_assignments.csv",
)
FIGURE_FILES = (
    "spatial_dbscan_clusters.png",
    "spatial_dbscan_sensitivity.png",
)
EXPECTED_SENSITIVITY = {
    10: (4, 12, 29),
    15: (3, 14, 27),
    20: (3, 15, 26),
    25: (3, 16, 25),
}


def cluster_labels(cells, eps_km):
    """Cluster longitude/latitude cell centers using haversine distance."""
    coordinates = cells[["LatitudeCenter", "LongitudeCenter"]].to_numpy(
        dtype=np.float64
    )
    coordinates_radians = np.radians(coordinates)
    model = DBSCAN(
        eps=eps_km / EARTH_RADIUS_KM,
        min_samples=MIN_SAMPLES,
        metric="haversine",
        algorithm="ball_tree",
    )
    return model.fit_predict(coordinates_radians)


def summarize_clusters(cells, labels):
    """Summarize non-noise clusters without treating noise as a cluster."""
    clustered = cells.loc[labels != -1].copy()
    clustered["Cluster"] = labels[labels != -1]
    return (
        clustered.groupby("Cluster")
        .agg(
            CellCount=("Cluster", "size"),
            TotalEventCount=("TotalEventCount", "sum"),
            StartEventCount=("StartEventCount", "sum"),
            EndEventCount=("EndEventCount", "sum"),
            MeanLongitude=("LongitudeCenter", "mean"),
            MeanLatitude=("LatitudeCenter", "mean"),
            MaxCellEventCount=("TotalEventCount", "max"),
        )
        .reset_index()
        .sort_values("TotalEventCount", ascending=False)
    )


def _output_paths():
    return [
        *(TABLES_DIR / name for name in BASELINE_TABLES + SENSITIVITY_TABLES),
        *(FIGURES_DIR / name for name in FIGURE_FILES),
    ]


def _write_csv(frame, path):
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def _save_figure(figure, path, dpi):
    temporary = path.with_suffix(path.suffix + ".tmp")
    if path.exists() or temporary.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    figure.savefig(temporary, format="png", dpi=dpi, bbox_inches="tight")
    plt.close(figure)
    temporary.replace(path)


def validate_existing_outputs():
    """Validate a prior complete result set without rewriting any files."""
    paths = _output_paths()
    existing = [path for path in paths if path.exists()]
    if not existing:
        return False
    if len(existing) != len(paths):
        raise FileExistsError(
            "Some DBSCAN outputs already exist. Refusing to overwrite a partial set."
        )

    baseline = pd.read_csv(TABLES_DIR / BASELINE_TABLES[0])
    baseline_summary = pd.read_csv(TABLES_DIR / BASELINE_TABLES[1])
    if len(baseline) != EXPECTED_CELLS:
        raise ValueError("Existing baseline assignment table has an unexpected row count.")
    baseline_labels = baseline["Cluster"].to_numpy()
    if (
        len(set(baseline_labels) - {-1}) != 3
        or int(np.sum(baseline_labels != -1)) != 14
        or int(np.sum(baseline_labels == -1)) != 27
        or len(baseline_summary) != 3
        or int(baseline_summary["CellCount"].sum()) != 14
    ):
        raise ValueError("Existing baseline DBSCAN outputs failed validation.")

    comparison = pd.read_csv(TABLES_DIR / SENSITIVITY_TABLES[0])
    if len(comparison) != len(EXPECTED_SENSITIVITY):
        raise ValueError("Existing DBSCAN sensitivity comparison has an unexpected size.")
    for eps_km, expected in EXPECTED_SENSITIVITY.items():
        row = comparison.loc[comparison["EpsKm"].eq(eps_km)]
        actual = (
            int(row.iloc[0]["NumberOfClusters"]),
            int(row.iloc[0]["ClusteredCells"]),
            int(row.iloc[0]["NoiseCells"]),
        ) if len(row) == 1 else None
        if actual != expected:
            raise ValueError(f"Existing {eps_km} km sensitivity result failed validation.")

    assignments = pd.read_csv(TABLES_DIR / SENSITIVITY_TABLES[2])
    cluster_summary = pd.read_csv(TABLES_DIR / SENSITIVITY_TABLES[1])
    if (
        len(assignments) != EXPECTED_CELLS * len(EXPECTED_SENSITIVITY)
        or len(cluster_summary) != sum(x[0] for x in EXPECTED_SENSITIVITY.values())
        or any(
            int((assignments["EpsKm"] == eps_km).sum()) != EXPECTED_CELLS
            for eps_km in EXPECTED_SENSITIVITY
        )
    ):
        raise ValueError("Existing DBSCAN sensitivity detail tables failed validation.")
    if any(path.stat().st_size == 0 for path in paths if path.suffix == ".png"):
        raise ValueError("At least one existing DBSCAN figure is empty.")
    return True


def _load_high_concentration_cells():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(f"High-concentration cell table not found: {INPUT_FILE}")
    cells = pd.read_csv(INPUT_FILE)
    required = {
        "LongitudeCenter",
        "LatitudeCenter",
        "StartEventCount",
        "EndEventCount",
    }
    missing = required.difference(cells.columns)
    if missing:
        raise ValueError(
            "High-concentration table is missing columns: "
            + ", ".join(sorted(missing))
        )
    if len(cells) != EXPECTED_CELLS:
        raise ValueError(
            f"Expected {EXPECTED_CELLS} high-concentration cells; found {len(cells)}."
        )
    coordinate_columns = ["LongitudeCenter", "LatitudeCenter"]
    if cells[coordinate_columns].isna().any().any():
        raise ValueError("High-concentration cells contain missing coordinates.")
    if (
        ~cells["LongitudeCenter"].between(-180, 180)
        | ~cells["LatitudeCenter"].between(-90, 90)
    ).any():
        raise ValueError("High-concentration cell coordinates are out of range.")

    calculated_total = cells["StartEventCount"] + cells["EndEventCount"]
    if "TotalEventCount" in cells and not cells["TotalEventCount"].equals(calculated_total):
        if not cells["TotalEventCount"].eq(calculated_total).all():
            raise ValueError("Stored total counts do not equal start plus end counts.")
    cells["TotalEventCount"] = calculated_total
    return cells


def run_baseline(cells):
    labels = cluster_labels(cells, BASELINE_EPS_KM)
    assignments = cells.copy()
    assignments["Cluster"] = labels
    summary = summarize_clusters(cells, labels)
    clusters = len(set(labels) - {-1})
    clustered = int(np.sum(labels != -1))
    noise = int(np.sum(labels == -1))
    if (clusters, clustered, noise) != (3, 14, 27):
        raise ValueError(
            f"Baseline expected (3 clusters, 14 clustered, 27 noise); "
            f"found ({clusters}, {clustered}, {noise})."
        )
    return assignments, summary


def run_sensitivity(cells):
    comparison_rows = []
    summary_frames = []
    assignment_frames = []

    for eps_km in EPS_VALUES_KM:
        labels = cluster_labels(cells, eps_km)
        clusters = len(set(labels) - {-1})
        noise = int(np.sum(labels == -1))
        clustered = len(labels) - noise
        sizes = (
            pd.Series(labels[labels != -1])
            .value_counts()
            .sort_values(ascending=False)
            .tolist()
        )
        comparison_rows.append(
            {
                "EpsKm": eps_km,
                "MinSamples": MIN_SAMPLES,
                "NumberOfClusters": clusters,
                "ClusteredCells": clustered,
                "NoiseCells": noise,
                "NoisePercentage": round(noise / len(cells) * 100, 2),
                "ClusterSizes": ", ".join(map(str, sizes)),
            }
        )
        assignment = cells.copy()
        assignment["EpsKm"] = eps_km
        assignment["Cluster"] = labels
        assignment_frames.append(assignment)
        summary = summarize_clusters(cells, labels)
        summary.insert(0, "EpsKm", eps_km)
        summary_frames.append(summary)

    comparison = pd.DataFrame(comparison_rows)
    for row in comparison.itertuples(index=False):
        expected = EXPECTED_SENSITIVITY[int(row.EpsKm)]
        actual = (row.NumberOfClusters, row.ClusteredCells, row.NoiseCells)
        if actual != expected:
            raise ValueError(
                f"{row.EpsKm} km sensitivity expected {expected}; found {actual}."
            )
    return (
        comparison,
        pd.concat(summary_frames, ignore_index=True),
        pd.concat(assignment_frames, ignore_index=True),
    )


def _plot_baseline(assignments):
    figure, axis = plt.subplots(figsize=(11, 8))
    axis.scatter(
        assignments["LongitudeCenter"],
        assignments["LatitudeCenter"],
        c=assignments["Cluster"],
        cmap="tab20",
        s=40 + 100 * assignments["TotalEventCount"] / assignments["TotalEventCount"].max(),
        edgecolors="black",
        linewidths=0.4,
        alpha=0.85,
    )
    noise = assignments.loc[assignments["Cluster"].eq(-1)]
    if not noise.empty:
        axis.scatter(
            noise["LongitudeCenter"],
            noise["LatitudeCenter"],
            marker="x",
            color="black",
            s=60,
            label="Noise / isolated cells",
        )
        axis.legend()
    axis.set_title(
        f"DBSCAN Clustering of High-Concentration Cells "
        f"(eps={BASELINE_EPS_KM} km)"
    )
    axis.set_xlabel("Longitude")
    axis.set_ylabel("Latitude")
    axis.grid(alpha=0.25)
    figure.tight_layout()
    _save_figure(figure, FIGURES_DIR / FIGURE_FILES[0], dpi=200)


def _plot_sensitivity(comparison, assignments):
    figure, axes = plt.subplots(2, 2, figsize=(15, 11), sharex=True, sharey=True)
    axes = axes.flatten()
    for axis, eps_km in zip(axes, EPS_VALUES_KM):
        subset = assignments.loc[assignments["EpsKm"].eq(eps_km)]
        for label in sorted(subset["Cluster"].unique()):
            points = subset.loc[subset["Cluster"].eq(label)]
            if label == -1:
                axis.scatter(
                    points["LongitudeCenter"],
                    points["LatitudeCenter"],
                    c="black",
                    marker="x",
                    s=65,
                    label="Noise / isolated",
                )
            else:
                axis.scatter(
                    points["LongitudeCenter"],
                    points["LatitudeCenter"],
                    s=points["TotalEventCount"] / subset["TotalEventCount"].max() * 180,
                    alpha=0.75,
                    label=f"Cluster {label}",
                )
        result = comparison.loc[comparison["EpsKm"].eq(eps_km)].iloc[0]
        axis.set_title(
            f"DBSCAN: eps={eps_km} km | "
            f"Clusters={result['NumberOfClusters']} | "
            f"Noise={result['NoiseCells']}"
        )
        axis.set_xlabel("Longitude")
        axis.set_ylabel("Latitude")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=8)
    figure.suptitle("DBSCAN Sensitivity Analysis (High-Concentration Cells)", fontsize=14)
    figure.tight_layout()
    _save_figure(figure, FIGURES_DIR / FIGURE_FILES[1], dpi=300)


def main():
    if validate_existing_outputs():
        print("Existing DBSCAN outputs are complete and validated; no files were rewritten.")
        return
    existing = [path for path in _output_paths() if path.exists()]
    temporary = [
        path.with_suffix(path.suffix + ".tmp")
        for path in _output_paths()
        if path.with_suffix(path.suffix + ".tmp").exists()
    ]
    if existing or temporary:
        raise FileExistsError(
            "Refusing to overwrite existing or partial DBSCAN outputs: "
            + ", ".join(str(path) for path in existing + temporary)
        )

    cells = _load_high_concentration_cells()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    baseline, baseline_summary = run_baseline(cells)
    comparison, sensitivity_summary, sensitivity_assignments = run_sensitivity(cells)

    _write_csv(baseline, TABLES_DIR / BASELINE_TABLES[0])
    _write_csv(baseline_summary, TABLES_DIR / BASELINE_TABLES[1])
    _write_csv(comparison, TABLES_DIR / SENSITIVITY_TABLES[0])
    _write_csv(sensitivity_summary, TABLES_DIR / SENSITIVITY_TABLES[1])
    _write_csv(sensitivity_assignments, TABLES_DIR / SENSITIVITY_TABLES[2])

    _plot_baseline(baseline)
    _plot_sensitivity(comparison, sensitivity_assignments)
    if not validate_existing_outputs():
        raise ValueError("DBSCAN outputs were not fully written and validated.")

    print("STEP 17: baseline DBSCAN passed (eps=15 km, min_samples=2)")
    print("Clusters: 3 | Clustered cells: 14 | Noise cells: 27")
    print("STEP 18: sensitivity analysis passed")
    print(comparison.to_string(index=False))
    print(f"Tables: {TABLES_DIR}")
    print(f"Figures: {FIGURES_DIR}")


if __name__ == "__main__":
    main()
