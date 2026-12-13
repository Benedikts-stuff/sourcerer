import datetime as dt
import os
from contextlib import closing

import support
from sourcerer import config, db


class DatabaseTest(support.TempDataDirTestCase):
    def test_connect_creates_data_dir_and_table(self):
        with closing(db.connect()):
            pass
        self.assertTrue(os.path.isfile(config.db_path()))
        self.assertEqual(os.path.dirname(config.db_path()), self.data_dir)

    def test_insert_load_update_delete(self):
        with closing(db.connect()) as conn:
            db.insert_snippet(conn, "https://example.org/a", "A", dt.date(2024, 3, 14), "hl", "sum", "X/Y")
            db.insert_snippet(conn, "https://example.org/b", "B", " ", "hl2", "", "", "t1, t2")
            df = db.load_snippets(conn)
            self.assertEqual(list(df.columns), ["id", "title", "url", "published", "highlight", "summary",
                                                "tag_path", "tags", "created"])
            self.assertEqual(df["title"].tolist(), ["B", "A"])  # newest first
            row_a = df[df["title"] == "A"].iloc[0]
            self.assertEqual(row_a["published"], "2024-03-14")
            self.assertEqual(row_a["tags"], "")
            self.assertRegex(row_a["created"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{6}$")

            db.update_snippets(conn, [(int(row_a["id"]), "https://example.org/a2", "A2", "2024-01-01", "Z", "t", "h", "s")])
            db.delete_snippets(conn, [int(df[df["title"] == "B"].iloc[0]["id"])])
            rows = conn.execute("SELECT url, title, published, tag_path, tags, highlight, summary FROM snippets").fetchall()
        self.assertEqual(rows, [("https://example.org/a2", "A2", "2024-01-01", "Z", "t", "h", "s")])

    def test_data_dir_override(self):
        self.assertEqual(config.data_dir(), self.data_dir)
        os.environ.pop("SOURCERER_DATA_DIR")
        self.assertEqual(os.path.realpath(config.data_dir()),
                         os.path.realpath(os.path.join(os.getcwd(), "knowledge_store")))


if __name__ == "__main__":
    import unittest
    unittest.main()
