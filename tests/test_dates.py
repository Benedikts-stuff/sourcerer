import unittest
from unittest import mock

import support  # noqa: F401  (sets up sys.path and a temp data dir)
from sourcerer import dates

URL = "https://example.org/article"

# fixture -> (ISO date of the best candidate, confidence, source of the best candidate)
EXPECTED = {
    "01_jsonld_newsarticle.html": ("2024-03-14T08:30:00+00:00", 0.95, "structured"),
    "02_meta_only.html": ("2023-11-02T00:00:00+00:00", 0.90, "htmldate"),
    "03_time_elements.html": ("2022-06-30T00:00:00+00:00", 0.90, "htmldate"),
    "04_microdata_blogposting.html": ("2021-01-20T00:00:00+00:00", 0.90, "htmldate"),
    "05_text_heuristic.html": ("2020-05-17T00:00:00+00:00", 0.90, "htmldate"),
    "06_no_date.html": (None, 0.0, None),
    "07_jsonld_type_list.html": ("2019-09-09T00:00:00+00:00", 0.95, "structured"),
    "08_mixed_conflict.html": ("2018-03-31T00:00:00+00:00", 0.95, "structured"),
}


class ExtractPublishedTest(unittest.TestCase):
    def check(self, name, expected):
        date, conf, cands = dates.extract_published(URL, html=support.read_fixture(name))
        iso, exp_conf, source = expected
        self.assertEqual(date.isoformat() if date else None, iso, name)
        self.assertAlmostEqual(conf, exp_conf, msg=name)
        if source is None:
            self.assertEqual(cands, [])
        else:
            self.assertEqual(cands[0][0], source, name)

    def test_fixtures(self):
        for name, expected in EXPECTED.items():
            with self.subTest(name):
                self.check(name, expected)

    def test_regex_fallback_when_nothing_else_matches(self):
        with mock.patch.object(dates, "hd_find_date", side_effect=RuntimeError("off")):
            self.check("05_text_heuristic.html", ("2020-05-17T00:00:00+00:00", 0.30, "heuristic"))

    def test_meta_tags_win_without_other_signals(self):
        with mock.patch.object(dates, "hd_find_date", side_effect=RuntimeError("off")):
            date, conf, cands = dates.extract_published(URL, html=support.read_fixture("02_meta_only.html"))
        self.assertEqual(date.isoformat(), "2023-11-02T08:00:00+00:00")
        self.assertEqual(conf, 0.60)
        self.assertEqual([c[:2] for c in cands], [("meta", "article:published_time"), ("meta", "dc.date")])

    def test_structured_beats_newer_semantic_and_meta(self):
        _, _, cands = dates.extract_published(URL, html=support.read_fixture("08_mixed_conflict.html"))
        sources = [c[0] for c in cands]
        self.assertEqual(sources, sorted(sources, key=lambda s: -dates.SOURCE_RANK[s]))

    def test_fetches_with_browser_headers_when_no_html_given(self):
        response = mock.Mock(text=support.read_fixture("01_jsonld_newsarticle.html"), url="https://example.org/final")
        with mock.patch.object(dates.requests, "get", return_value=response) as get:
            date, conf, _ = dates.extract_published("https://example.org/start?x=1")
        self.assertEqual(conf, 0.95)
        kwargs = get.call_args.kwargs
        self.assertEqual(kwargs["timeout"], 15)
        self.assertEqual(kwargs["headers"]["Referer"], "https://example.org/")
        self.assertIn("Mozilla/5.0", kwargs["headers"]["User-Agent"])

    def test_fetch_failure_returns_empty_result(self):
        with mock.patch.object(dates.requests, "get", side_effect=OSError("down")):
            self.assertEqual(dates.extract_published("https://example.org/x"), (None, 0.0, []))


class ToUtcTest(unittest.TestCase):
    def test_parsing(self):
        self.assertIsNone(dates._to_aware_utc_from_str(""))
        self.assertIsNone(dates._to_aware_utc_from_str("not a date"))
        self.assertEqual(dates._to_aware_utc_from_str("2024-01-02T03:04:05+02:00").isoformat(),
                         "2024-01-02T01:04:05+00:00")
        self.assertEqual(dates._to_aware_utc_from_str("2024-01-02").isoformat(), "2024-01-02T00:00:00+00:00")
        self.assertEqual(dates._to_aware_utc_from_any(["2020-01-01", "2021-01-01"]).year, 2020)
        self.assertIsNone(dates._to_aware_utc_from_any(None))


if __name__ == "__main__":
    unittest.main()
