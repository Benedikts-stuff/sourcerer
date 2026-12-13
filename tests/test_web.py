import contextlib
import io
import unittest
from unittest import mock

import support  # noqa: F401
from sourcerer import web


def response(text, status=200):
    r = mock.Mock(text=text)
    r.raise_for_status.side_effect = RuntimeError("http") if status >= 400 else None
    return r


class TitleTest(unittest.TestCase):
    def title(self, resp=None, error=None):
        with mock.patch.object(web.requests, "get", return_value=resp, side_effect=error) as get, \
                contextlib.redirect_stdout(io.StringIO()):
            result = web.extract_title_from_url("https://example.org/a")
        return result, get

    def test_prefers_h1(self):
        title, get = self.title(response("<title>T</title><h1> Head <b>line</b></h1>"))
        self.assertEqual(title, "Head line")
        self.assertEqual(get.call_args.kwargs["timeout"], 10)

    def test_falls_back_to_title(self):
        self.assertEqual(self.title(response("<title> Only Title </title><h1> </h1>"))[0], "Only Title")

    def test_none_when_unavailable(self):
        self.assertIsNone(self.title(response("<p>x</p>"))[0])
        self.assertIsNone(self.title(response("<h1>x</h1>", status=500))[0])
        self.assertIsNone(self.title(error=OSError("down"))[0])


class HelpersTest(unittest.TestCase):
    def test_headers(self):
        h = web.build_headers("https://news.example.com/path?q=1")
        self.assertEqual(h["Referer"], "https://news.example.com/")
        self.assertEqual(web.build_headers("http://a.example/", ua="UA")["User-Agent"], "UA")

    def test_highlight_link(self):
        self.assertEqual(web.make_highlight_link("https://example.org/p", "hello world & more"),
                         "https://example.org/p#:~:text=hello%20world%20%26%20more")


if __name__ == "__main__":
    unittest.main()
