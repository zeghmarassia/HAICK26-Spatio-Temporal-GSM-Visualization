"""Tests for DBSCAN coordinate preparation and spatial summaries."""

import runpy
import unittest
from pathlib import Path

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
SPATIAL = runpy.run_path(str(PROJECT_DIR / "src" / "04_spatial_analysis.py"))
cluster_labels = SPATIAL["cluster_labels"]


class SpatialDbscanTests(unittest.TestCase):
    def test_haversine_clustering_uses_latitude_then_longitude(self):
        cells = pd.DataFrame(
            {
                "LongitudeCenter": [0.0, 0.01, 10.0],
                "LatitudeCenter": [0.0, 0.0, 10.0],
            }
        )

        labels = cluster_labels(cells, eps_km=2)

        self.assertEqual(labels[0], labels[1])
        self.assertNotEqual(labels[0], -1)
        self.assertEqual(labels[2], -1)


if __name__ == "__main__":
    unittest.main()
