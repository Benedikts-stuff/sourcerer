import unittest

import pandas as pd

import support  # noqa: F401
from sourcerer.table import CHECK_COL, build_table, compute_updates

VIEW = pd.DataFrame([
    (7, "Title", "https://example.org/a", "2025-01-01", "H" * 200, "S" * 400, "A/B", "x", "2025-01-01 00:00:00"),
    (8, "Other", "https://example.org/b", "2024-01-01", "short", "", "", "", "2025-01-02 00:00:00"),
], columns=["id", "title", "url", "published", "highlight", "summary", "tag_path", "tags", "created"])


class BuildTableTest(unittest.TestCase):
    def test_columns_keep_full_text(self):
        table = build_table(VIEW)
        self.assertEqual(list(table.columns),
                         [CHECK_COL, "id", "tag", "title", "published", "url", "highlight", "summary", "tags", "created"])
        self.assertFalse(table[CHECK_COL].any())
        self.assertEqual(len(table.loc[0, "highlight"]), 200)
        self.assertEqual(len(table.loc[0, "summary"]), 400)

    def test_empty_view(self):
        self.assertEqual(len(build_table(VIEW.iloc[0:0])), 0)


class ComputeUpdatesTest(unittest.TestCase):
    def test_edit_is_detected_and_normalised(self):
        table = build_table(VIEW)
        edited = table.copy()
        edited.loc[1, "title"] = "  New title "
        edited.loc[1, "tag"] = "/C/D/"
        self.assertEqual(compute_updates(table, edited),
                         [(8, "https://example.org/b", "New title", "2024-01-01", "C/D", "", "short", "")])

    def test_unedited_table_yields_no_updates(self):
        view = VIEW.copy()
        view.loc[1, "published"] = " "  # placeholder written for pages without a date
        view.loc[0, "title"] = "Title with trailing space "
        table = build_table(view)
        self.assertEqual(compute_updates(table, table.copy()), [])

    def test_editing_one_field_keeps_long_text_intact(self):
        table = build_table(VIEW)
        edited = table.copy()
        edited.loc[0, "title"] = "Renamed"
        (update,) = compute_updates(table, edited)
        self.assertEqual(update[2], "Renamed")
        self.assertEqual((len(update[6]), len(update[7])), (200, 400))

    def test_rows_missing_from_edit_are_ignored(self):
        table = build_table(VIEW)
        self.assertEqual(compute_updates(table, table.iloc[1:]), [])


if __name__ == "__main__":
    unittest.main()
