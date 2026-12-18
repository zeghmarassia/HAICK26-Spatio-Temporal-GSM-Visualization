"""Tests for GSM feature engineering."""

import runpy
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
FEATURES = runpy.run_path(str(PROJECT_DIR / "src" / "03_feature_engineering.py"))
engineer_batch = FEATURES["engineer_batch"]
haversine_km = FEATURES["haversine_km"]


def make_batch(timestamps, durations, negative_intervals=None, start_valid=None, end_valid=None):
    row_count = len(timestamps)
    if negative_intervals is None:
        negative_intervals = [False] * row_count
    if start_valid is None:
        start_valid = [True] * row_count
    if end_valid is None:
        end_valid = [True] * row_count
    return pd.DataFrame(
        {
            "EventStartTimestamp": pd.to_datetime(timestamps),
            "DurationSeconds": durations,
            "negative_interval": negative_intervals,
            "duration_malformed": [False] * row_count,
            "start_coordinate_valid": start_valid,
            "end_coordinate_valid": end_valid,
            "StartLongitude": [2.0] * row_count,
            "StartLatitude": [36.0] * row_count,
            "EndLongitude": [2.0] * row_count,
            "EndLatitude": [36.0] * row_count,
        }
    )


class FeatureEngineeringTests(unittest.TestCase):
    def test_temporal_features_and_weekend_definition(self):
        result = engineer_batch(
            make_batch(
                ["2023-03-03 12:00:00", "2023-03-04 12:00:00", "2023-03-05 12:00:00"],
                [1, 1, 1],
            )
        )

        self.assertEqual(result["EventDate"].tolist(), [date(2023, 3, 3), date(2023, 3, 4), date(2023, 3, 5)])
        self.assertEqual(result["EventWeekday"].tolist(), [4, 5, 6])
        self.assertEqual(result["EventWeekdayName"].tolist(), ["Friday", "Saturday", "Sunday"])
        self.assertEqual(result["IsWeekend"].tolist(), [False, True, True])

    def test_duration_bins_retain_long_values_and_exclude_invalid_intervals(self):
        durations = [0, 59, 60, 300, 900, 3600, 86400, 90000, None, 120]
        result = engineer_batch(
            make_batch(
                ["2023-03-01 00:00:00"] * len(durations),
                durations,
                negative_intervals=[False] * 9 + [True],
            )
        )

        self.assertEqual(
            result["DurationCategory"].fillna("<missing>").tolist(),
            [
                "Under 1 minute",
                "Under 1 minute",
                "1-5 minutes",
                "5-15 minutes",
                "15-60 minutes",
                "1-24 hours",
                "Over 24 hours",
                "Over 24 hours",
                "<missing>",
                "<missing>",
            ],
        )

    def test_partial_coordinates_are_preserved_without_separation(self):
        batch = make_batch(
            ["2023-03-01 00:00:00", "2023-03-01 00:00:01"],
            [1, 1],
            start_valid=[True, True],
            end_valid=[False, True],
        )
        batch.loc[0, ["EndLongitude", "EndLatitude"]] = np.nan
        result = engineer_batch(batch)

        self.assertEqual(result["StartPointAvailable"].tolist(), [True, True])
        self.assertEqual(result["EndPointAvailable"].tolist(), [False, True])
        self.assertTrue(pd.isna(result.loc[0, "EndpointSeparationKm"]))
        self.assertEqual(result.loc[1, "EndpointSeparationKm"], 0.0)

    def test_haversine_uses_longitude_latitude_degrees(self):
        distance = haversine_km(
            np.array([0.0]),
            np.array([0.0]),
            np.array([1.0]),
            np.array([0.0]),
        )

        self.assertAlmostEqual(float(distance[0]), 111.195, places=2)


if __name__ == "__main__":
    unittest.main()
