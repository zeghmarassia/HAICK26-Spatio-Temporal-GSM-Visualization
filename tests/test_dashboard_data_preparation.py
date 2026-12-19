"""Focused tests for dashboard spatial and interval aggregates."""

import runpy
import unittest
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
PREPARATION = runpy.run_path(
    str(PROJECT_DIR / "src" / "09_dashboard_data_preparation.py")
)
GRID = runpy.run_path(str(PROJECT_DIR / "src" / "spatial_grid.py"))


class DashboardDataPreparationTests(unittest.TestCase):
    def test_interval_overlap_uses_half_open_windows(self):
        overlap = PREPARATION["interval_overlap_seconds"]
        start = pd.Timestamp("2023-03-01 00:50:00")
        end = pd.Timestamp("2023-03-01 01:10:00")

        self.assertEqual(
            overlap(
                start,
                end,
                pd.Timestamp("2023-03-01 01:00:00"),
                pd.Timestamp("2023-03-01 02:00:00"),
            ),
            600.0,
        )
        self.assertEqual(
            overlap(
                start,
                end,
                pd.Timestamp("2023-03-01 01:10:00"),
                pd.Timestamp("2023-03-01 02:10:00"),
            ),
            0.0,
        )
        self.assertIsNone(overlap(pd.NaT, end, start, end))
        with self.assertRaises(ValueError):
            overlap(end, start, start, end)

    def test_interval_bin_differences_match_exact_hourly_overlaps(self):
        accumulate = PREPARATION["accumulate_interval_bins"]
        finalize = PREPARATION["finalize_interval_bins"]
        bin_seconds = 3_600
        starts = np.array([10, 3_590, 3_600, 7_200], dtype=np.int64)
        ends = np.array([20, 7_210, 7_200, 7_200], dtype=np.int64)
        valid = np.array([True, True, True, False])
        active_difference = np.zeros(4, dtype=np.int64)
        duration_difference = np.zeros(4, dtype=np.int64)
        edge_duration = np.zeros(3, dtype=np.int64)

        total_overlap = accumulate(
            starts,
            ends,
            valid,
            bin_seconds,
            0,
            active_difference,
            duration_difference,
            edge_duration,
        )
        active, overlap = finalize(
            active_difference, duration_difference, edge_duration
        )

        self.assertEqual(active.tolist(), [2, 2, 1])
        self.assertEqual(overlap.tolist(), [20, 7_200, 10])
        self.assertEqual(total_overlap, 7_230)

    def test_grid_assignment_matches_shared_0_1_degree_edges(self):
        assign = GRID["assign_grid_centers"]
        lon_edges = GRID["LON_EDGES"]
        lat_edges = GRID["LAT_EDGES"]

        inside, longitude, latitude = assign(
            [lon_edges[0], lon_edges[-1], lon_edges[-1] + 0.01],
            [lat_edges[0], lat_edges[-1], 0.0],
        )

        self.assertEqual(inside.tolist(), [True, True, False])
        self.assertEqual((longitude[0], latitude[0]), (-8.45, -6.65))
        self.assertEqual(
            (longitude[1], latitude[1]),
            (
                round(lon_edges[-1] - 0.05, 2),
                round(lat_edges[-1] - 0.05, 2),
            ),
        )

    def test_cell_summary_preserves_duration_percentiles_and_observation_counts(self):
        grid_size = PREPARATION["GRID_CELL_COUNT"]
        cell_id = int(
            GRID["grid_cell_ids"](np.array([0]), np.array([0]))[0]
        )
        start_count = np.zeros(grid_size, dtype=np.int64)
        end_count = np.zeros(grid_size, dtype=np.int64)
        duration_count = np.zeros(grid_size, dtype=np.int64)
        duration_sum = np.zeros(grid_size, dtype=np.int64)
        start_count[cell_id] = 4
        end_count[cell_id] = 1
        duration_count[cell_id] = 3
        duration_sum[cell_id] = 60
        daily_cells = {
            cell_id * 2: [2, 0, 2, 30, 0b01],
            cell_id * 2 + 1: [2, 1, 1, 30, 0b10],
        }

        summary = PREPARATION["_spatial_summary_frame"](
            start_count,
            end_count,
            duration_count,
            duration_sum,
            {cell_id: [np.array([10, 20]), np.array([30])]},
            daily_cells,
            2,
        )

        self.assertEqual(len(summary), 1)
        row = summary.iloc[0]
        self.assertEqual(row["EventCount"], 4)
        self.assertEqual(row["StartEndpointCount"], 4)
        self.assertEqual(row["EndEndpointCount"], 1)
        self.assertEqual(row["RecordedDurationCount"], 3)
        self.assertEqual(row["RecordedDurationSumSeconds"], 60)
        self.assertEqual(row["MeanRecordedDurationSeconds"], 20)
        self.assertEqual(row["MedianRecordedDurationSeconds"], 20)
        self.assertEqual(row["P90RecordedDurationSeconds"], 28)
        self.assertEqual(row["ObservedDateCount"], 2)
        self.assertEqual(row["SourceReportCount"], 2)

    def test_event_value_aggregates_keep_missing_values_separate(self):
        summary, daily = PREPARATION["_event_value_frames"](
            Counter({2.0: 3, 1.0: 2, None: 1}),
            Counter({(0, 1.0): 2, (0, None): 1, (1, 2.0): 3}),
            19_000,
        )

        numeric = summary.loc[summary["EventValueStatus"].eq("numeric")]
        missing = summary.loc[
            summary["EventValueStatus"].eq("missing_or_nonnumeric")
        ].iloc[0]
        self.assertEqual(numeric["EventCount"].sum(), 5)
        self.assertEqual(missing["EventCount"], 1)
        self.assertEqual(daily["EventCount"].sum(), 6)
        self.assertEqual(
            int(daily["EventValueStatus"].eq("missing_or_nonnumeric").sum()),
            1,
        )

    def test_missing_source_coordinate_is_distinct_from_invalid_coordinates(self):
        frame = pd.DataFrame(
            {"StartLongLat": [None, "", "2.0,36.0"]}
        )

        missing = PREPARATION["_source_coordinate_missing"](
            frame, "StartLongLat"
        )

        self.assertEqual(missing.tolist(), [True, True, False])


if __name__ == "__main__":
    unittest.main()
