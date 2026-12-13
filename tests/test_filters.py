import datetime as dt
import unittest

import pandas as pd

import support  # noqa: F401
from sourcerer.filters import filter_snippets

ROWS = [
    (1, "Vector Databases", "https://example.com/a", "2025-06-12", "ANN search", "HNSW vs IVF", "Research/ML/Retrieval", "", "2025-07-01 12:00:00.000000"),
    (2, "Bike Sharing", "https://example.org/b", "2025-05-03", "300 bikes", "pilot", "Mobility/Urban", "", "2025-06-28 11:00:00.000000"),
    (3, "SQLite Tips", "https://example.net/c", "2024-11-20", "WAL mode", None, "Engineering/Databases", "sqlite", "2025-06-25 10:00:00.000000"),
    (4, "Attention", "https://example.com/d", "2024-09-01", "tokens", "", "Research/ML", "", "2025-06-22 09:00:00.000000"),
    (5, "Untagged", "https://example.org/e", " ", "quote", "", "", "", "2025-06-19 08:00:00.000000"),
]
DF = pd.DataFrame(ROWS, columns=["id", "title", "url", "published", "highlight", "summary", "tag_path", "tags", "created"])


def ids(df):
    return df["id"].tolist()


class FilterSnippetsTest(unittest.TestCase):
    def test_no_filters_returns_copy_of_everything(self):
        out = filter_snippets(DF)
        self.assertEqual(ids(out), [1, 2, 3, 4, 5])
        self.assertIsNot(out, DF)

    def test_tag_prefix(self):
        self.assertEqual(ids(filter_snippets(DF, tag="Research/ML")), [1, 4])
        self.assertEqual(ids(filter_snippets(DF, tag="Research")), [1, 4])

    def test_untagged_only(self):
        self.assertEqual(ids(filter_snippets(DF, untagged_only=True)), [5])

    def test_date_range_includes_end_day(self):
        out = filter_snippets(DF, date_range=(dt.date(2025, 6, 25), dt.date(2025, 7, 1)))
        self.assertEqual(ids(out), [1, 2, 3])

    def test_incomplete_date_range_is_ignored(self):
        self.assertEqual(len(filter_snippets(DF, date_range=(dt.date(2025, 6, 25),))), 5)

    def test_keyword_is_case_insensitive_across_columns(self):
        self.assertEqual(ids(filter_snippets(DF, keyword="SQLITE")), [3])
        self.assertEqual(ids(filter_snippets(DF, keyword="example.org")), [2, 5])
        self.assertEqual(ids(filter_snippets(DF, keyword="2024")), [3, 4])

    def test_keyword_is_literal_text(self):
        self.assertEqual(ids(filter_snippets(DF, keyword="(")), [])
        self.assertEqual(ids(filter_snippets(DF, keyword="sqlite|bike")), [])
        self.assertEqual(ids(filter_snippets(DF, keyword="example.net")), [3])

    def test_filters_combine(self):
        out = filter_snippets(DF, tag="Research", date_range=(dt.date(2025, 6, 20), dt.date(2025, 6, 30)), keyword="tok")
        self.assertEqual(ids(out), [4])


if __name__ == "__main__":
    unittest.main()
