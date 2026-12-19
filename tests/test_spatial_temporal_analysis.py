"""Tests for spatial-temporal grid mapping and batch aggregation helpers."""

import runpy
import unittest
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
ANALYSIS = runpy.run_path(str(PROJECT_DIR / "src" / "05_temporal_analysis.py"))
assign_grid_centers = ANALYSIS["assign_grid_centers"]
cell_key = ANALYSIS["_cell_key"]
increment_grouped = ANALYSIS["_increment_grouped"]
GRID = runpy.run_path(str(PROJECT_DIR / "src" / "spatial_grid.py"))


class SpatialTemporalAnalysisTests(unittest.TestCase):
    def test_grid_assignment_handles_edges_and_invalid_coordinates(self):
        lon_edges = GRID["LON_EDGES"]
        lat_edges = GRID["LAT_EDGES"]
        inside, lon_center, lat_center = assign_grid_centers(
            [lon_edges[0], lon_edges[-1], lon_edges[-1] + 0.01, np.nan],
            [lat_edges[0], lat_edges[-1], 0.0, 0.0],
        )

        self.assertEqual(inside.tolist(), [True, True, False, False])
        self.assertEqual((lon_center[0], lat_center[0]), (-8.45, -6.65))
        self.assertTrue(np.isnan(lon_center[2]))
        self.assertTrue(np.isnan(lat_center[3]))

    def test_grid_keys_distinguish_neighboring_cells(self):
        keys = cell_key([3.05, 3.15, 3.05], [36.75, 36.75, 36.85])

        self.assertEqual(len(set(keys.tolist())), 3)

    def test_group_aggregation_accumulates_counts_for_each_batch(self):
        counter = Counter()
        frame = pd.DataFrame(
            {
                "Date": ["2023-03-01", "2023-03-01", "2023-03-02"],
                "Hour": [4, 4, 5],
                "Cluster": [0, 0, -1],
            }
        )

        increment_grouped(counter, frame, ["Date", "Hour", "Cluster"], "Start")
        increment_grouped(counter, frame.iloc[:2], ["Date", "Hour", "Cluster"], "Start")

        self.assertEqual(
            counter,
            {
                ("2023-03-01", 4, 0, "Start"): 4,
                ("2023-03-02", 5, -1, "Start"): 1,
            },
        )

    def test_weekday_hour_aggregation_combines_cluster_assignments(self):
        counter = Counter()
        frame = pd.DataFrame(
            {
                "Weekday": [4, 4, 4],
                "Hour": [8, 8, 9],
                "Cluster": [0, -1, 0],
            }
        )

        increment_grouped(counter, frame, ["Weekday", "Hour"], "Start")

        self.assertEqual(counter[(4, 8, "Start")], 2)
        self.assertEqual(counter[(4, 9, "Start")], 1)


if __name__ == "__main__":
    unittest.main()
