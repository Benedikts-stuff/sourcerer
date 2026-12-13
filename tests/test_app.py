"""Headless dashboard tests with Streamlit's AppTest on a seeded demo database."""

import json
import os
import sqlite3

from streamlit.testing.v1 import AppTest

import support
from sourcerer import config


class DashboardTest(support.TempDataDirTestCase):
    def setUp(self):
        super().setUp()
        self.seed_demo()
        self.at = AppTest.from_file(support.MAIN_SCRIPT, default_timeout=60)
        self.at.run()

    def metrics(self):
        return {m.label: m.value for m in self.at.metric}

    def table_ids(self):
        return [int(i) for i in self.at.get("arrow_data_frame")[0].value["id"]]

    def button(self, label):
        return next(b for b in self.at.button if b.label == label)

    def test_initial_page(self):
        self.assertEqual(len(self.at.exception), 0)
        self.assertEqual(self.metrics()["Snippets"], "5")
        self.assertEqual(self.metrics()["Distinct Tags"], "4")  # the untagged snippet is not a tag
        self.assertEqual(self.metrics()["Untagged"], "1")
        self.assertEqual(sorted(self.table_ids()), [1, 2, 3, 4, 5])
        tree = self.at.sidebar.markdown[0].value
        self.assertIn("- **Research** (2)", tree)
        self.assertIn("    - **ML** (2)", tree)
        with open(config.active_tag_file()) as f:
            self.assertEqual(json.load(f), {"active_tag": ""})

    def test_detail_panel_links_and_copyable_url(self):
        # The newest snippet (id 1) is selected by default.
        links = {b.proto.label: b.proto.url for b in self.at.get("link_button")}
        url = "https://example.com/blog/vector-databases-explained"
        self.assertEqual(links["Open page"], url)
        self.assertEqual(links["Site search"], "https://www.google.com/search?q=site:example.com")
        self.assertTrue(links["Highlight"].startswith(url + "#:~:text=Approximate%20nearest"))
        self.assertIn(url, [c.value for c in self.at.code])
        self.assertNotIn("Copy URL", [b.label for b in self.at.button])

    def test_keyword_search_filters_table(self):
        self.at.text_input[0].input("sqlite").run()
        self.assertEqual(self.table_ids(), [3])

    def test_metrics_follow_tag_selection_immediately(self):
        self.at.sidebar.selectbox[0].select("Research/ML").run()
        self.assertEqual(self.metrics()["Snippets"], "2")
        self.assertEqual(sorted(self.table_ids()), [1, 4])

    def test_untagged_selection_shows_only_untagged(self):
        self.at.sidebar.selectbox[0].select("(untagged)").run()
        self.assertEqual(self.table_ids(), [5])
        self.assertEqual(self.metrics()["Snippets"], "1")
        with open(config.active_tag_file()) as f:
            self.assertEqual(json.load(f), {"active_tag": ""})

    def test_keyword_with_regex_characters_does_not_crash(self):
        self.at.text_input[0].input("(").run()
        self.assertEqual(len(self.at.exception), 0)
        self.assertEqual(self.metrics()["Snippets"], "0")

    def set_new_active_path(self, path):
        self.at.sidebar.text_input[0].input(path).run()
        self.button("➕ Set active tag to new path").click().run()

    def active_tag_file(self):
        with open(config.active_tag_file()) as f:
            return json.load(f)["active_tag"]

    def test_new_active_path_survives_further_interaction(self):
        self.set_new_active_path("New/Path/")
        self.assertEqual(self.active_tag_file(), "New/Path")
        self.at.text_input[0].input("anything").run()
        self.assertEqual(self.active_tag_file(), "New/Path")
        self.assertEqual(self.at.sidebar.selectbox[0].value, "New/Path")
        self.at.sidebar.selectbox[0].select("Research").run()
        self.assertEqual(self.active_tag_file(), "Research")

    def test_manual_tag_path_input_is_kept(self):
        self.set_new_active_path("New/Path")
        inputs = {t.label: t for t in self.at.text_input}
        self.assertEqual(inputs["Tag path"].value, "New/Path")
        inputs["URL"].input("https://example.com/manual")
        inputs["Tag path"].input("/Manual/Tag/")
        self.button("Save snippet").click().run()
        with sqlite3.connect(config.db_path()) as conn:
            tag = conn.execute("SELECT tag_path FROM snippets WHERE url = 'https://example.com/manual'").fetchone()[0]
        self.assertEqual(tag, "Manual/Tag")

    def test_metrics_follow_keyword(self):
        self.at.text_input[0].input("sqlite").run()
        self.assertEqual(self.metrics()["Snippets"], "1")

    def test_metrics_follow_date_range(self):
        import datetime as dt
        self.at.date_input[0].set_value((dt.date(2025, 6, 25), dt.date(2025, 7, 1))).run()
        self.assertEqual(self.metrics()["Snippets (2025-06-25–2025-07-01)"], "3")

    def test_manual_snippet_is_saved(self):
        inputs = {t.label: t for t in self.at.text_input}
        inputs["URL"].input("https://example.com/manual")
        inputs["Title"].input("Manual Entry")
        self.button("Save snippet").click().run()
        self.assertEqual(len(self.at.exception), 0)
        with sqlite3.connect(config.db_path()) as conn:
            titles = [r[0] for r in conn.execute("SELECT title FROM snippets")]
        self.assertIn("Manual Entry", titles)

    def test_save_without_edits_keeps_long_text(self):
        with sqlite3.connect(config.db_path()) as conn:
            conn.execute("INSERT INTO snippets (url, title, published, highlight, summary, tag_path, tags, created) "
                         "VALUES (?,?,?,?,?,?,?,?)",
                         ("https://example.com/long", "Long", " ", "H" * 200, "S" * 400, "Long/Test", "",
                          "2025-01-01 00:00:00.000001"))
        self.at.run()
        self.button(":floppy_disk: Save").click().run()
        self.assertEqual([t.value for t in self.at.toast], ["No changes detected."])
        with sqlite3.connect(config.db_path()) as conn:
            row = conn.execute("SELECT length(highlight), length(summary), published FROM snippets "
                               "WHERE url = 'https://example.com/long'").fetchone()
        self.assertEqual(row, (200, 400, " "))

    def test_detail_panel_handles_snippets_without_url(self):
        for url in ("", "www.example.com"):
            with self.subTest(url=url):
                with sqlite3.connect(config.db_path()) as conn:
                    conn.execute("DELETE FROM snippets WHERE created > '2030'")
                    conn.execute("INSERT INTO snippets (url, title, published, highlight, summary, tag_path, tags, created) "
                                 "VALUES (?,?,?,?,?,?,?,?)", (url, "No URL", " ", "hl", "", "", "", "2031-01-01 00:00:00"))
                at = AppTest.from_file(support.MAIN_SCRIPT, default_timeout=60)
                at.run()
                self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
                self.assertIn("**Title:** No URL", [m.value for m in at.main.markdown])

    def test_excel_export(self):
        self.button("Export Excel").click().run()
        self.assertTrue(os.path.isfile(config.export_path()))


if __name__ == "__main__":
    import unittest
    unittest.main()
