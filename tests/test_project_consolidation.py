"""Tests for Step 23 artifact inventory and CSV row counting."""

import runpy
import tempfile
import unittest
from pathlib import Path

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
CONSOLIDATION = runpy.run_path(
    str(PROJECT_DIR / "src" / "08_project_consolidation.py")
)


class ProjectConsolidationTests(unittest.TestCase):
    def test_csv_row_count_handles_quoted_newlines(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "quoted.csv"
            path.write_text('name,value\n"multi\nline",1\nsingle,2\n', encoding="utf-8")

            count = CONSOLIDATION["_csv_data_row_count"](path)

        self.assertEqual(count, 2)

    def test_inventory_includes_pending_tables_but_skips_placeholders(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            table_dir = project / "docs" / "tables"
            figure_dir = project / "docs" / "figures"
            table_dir.mkdir(parents=True)
            figure_dir.mkdir(parents=True)
            (table_dir / "existing.csv").write_text("a,b\n1,2\n", encoding="utf-8")
            (figure_dir / "existing.png").write_bytes(b"png")
            (figure_dir / ".gitkeep").write_bytes(b"")

            pending = {
                "project_key_metrics.csv": pd.DataFrame(
                    {"Metric": ["records"], "Value": [5]}
                ),
                "project_analysis_summary.csv": pd.DataFrame(
                    {"Step": ["23"], "Status": ["Completed"]}
                ),
            }
            pending_bytes = {
                name: CONSOLIDATION["_csv_bytes"](frame)
                for name, frame in pending.items()
            }
            inventory = CONSOLIDATION["build_artifact_inventory"](
                project, pending, pending_bytes
            )

        self.assertEqual(len(inventory), 4)
        self.assertEqual(inventory["Type"].value_counts().to_dict(), {
            "Table": 3,
            "Figure": 1,
        })
        existing = inventory.loc[inventory["Artifact"].eq("existing.csv")].iloc[0]
        self.assertEqual(existing["Rows"], 1)
        self.assertEqual(existing["Columns"], 2)
        self.assertNotIn(".gitkeep", inventory["Artifact"].tolist())


if __name__ == "__main__":
    unittest.main()
