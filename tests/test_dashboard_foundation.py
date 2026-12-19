"""Focused tests for dashboard configuration and aggregate loading."""

import unittest
from pathlib import Path
from unittest.mock import patch

from app.utils import data_loader
from app.utils.config import AGGREGATE_DIRECTORY, PROJECT_ROOT, aggregate_path
from app.utils.data_loader import DashboardDataError, load_aggregate


class DashboardFoundationTests(unittest.TestCase):
    def test_paths_resolve_from_repository_not_process_directory(self):
        self.assertEqual(PROJECT_ROOT, Path(__file__).resolve().parents[1])
        self.assertEqual(
            aggregate_path("spatial_cell_summary.csv"),
            AGGREGATE_DIRECTORY / "spatial_cell_summary.csv",
        )
        self.assertTrue(aggregate_path("spatial_cell_summary.csv").is_file())

    def test_loader_supports_column_projection(self):
        frame = load_aggregate(
            "spatial_cell_summary.csv",
            columns=("CellId", "EventCount"),
        )

        self.assertEqual(frame.columns.tolist(), ["CellId", "EventCount"])
        self.assertGreater(len(frame), 0)

    def test_loader_rejects_unknown_columns(self):
        with self.assertRaisesRegex(DashboardDataError, "Unsupported columns"):
            load_aggregate("spatial_cell_summary.csv", columns=("not_a_column",))

    def test_loader_reports_missing_prepared_file(self):
        with patch.dict(
            data_loader.AGGREGATE_FILES,
            {"spatial_cell_summary.csv": "missing_test_aggregate.csv"},
        ):
            with self.assertRaisesRegex(DashboardDataError, "is missing"):
                load_aggregate("spatial_cell_summary.csv")


if __name__ == "__main__":
    unittest.main()
