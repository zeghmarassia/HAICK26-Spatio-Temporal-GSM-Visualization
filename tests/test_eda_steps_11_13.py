"""Tests for coordinate and temporal EDA batch summaries."""

import runpy
import unittest
from pathlib import Path

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
EDA = runpy.run_path(str(PROJECT_DIR / "src" / "07_eda_steps_11_13.py"))
coordinate_batch_summary = EDA["coordinate_batch_summary"]
temporal_batch_summary = EDA["temporal_batch_summary"]


class EdaBatchSummaryTests(unittest.TestCase):
    def test_coordinate_summary_handles_partial_and_identical_endpoints(self):
        frame = pd.DataFrame(
            {
                "EventDescription": ["event", "event"],
                "start_coordinate_valid": [True, True],
                "end_coordinate_valid": [False, True],
                "start_coordinate_malformed": [False, False],
                "end_coordinate_malformed": [False, False],
                "start_coordinate_out_of_range": [False, False],
                "end_coordinate_out_of_range": [False, False],
                "StartLongitude": [2.0, 3.0],
                "StartLatitude": [36.0, 36.0],
                "EndLongitude": [float("nan"), 3.0],
                "EndLatitude": [float("nan"), 36.0],
            }
        )

        categories, quality, descriptions, grouped, identical = (
            coordinate_batch_summary(frame)
        )

        self.assertEqual(categories["Start only valid"], 1)
        self.assertEqual(categories["Both coordinates valid"], 1)
        self.assertEqual(quality["Start valid"], 2)
        self.assertEqual(quality["End missing"], 1)
        self.assertEqual(descriptions["event"], 2)
        self.assertEqual(grouped[("event", "Start only valid")], 1)
        self.assertEqual(identical, 1)

    def test_temporal_summary_counts_only_observed_timestamps(self):
        summary = temporal_batch_summary(
            pd.Series(["2023-03-01 01:00:00", None, "2023-03-02 02:00:00"])
        )

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["valid"], 2)
        self.assertEqual(summary["missing"], 1)
        self.assertEqual(summary["month"], {"2023-03": 2})
        self.assertEqual(summary["day"], {"2023-03-01": 1, "2023-03-02": 1})
        self.assertEqual(summary["hour"], {1: 1, 2: 1})


if __name__ == "__main__":
    unittest.main()
