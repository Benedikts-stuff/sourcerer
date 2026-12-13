"""Capture listener logic with clipboard, browser, network and LLM mocked out.

The real global hotkey / mouse hooks need a desktop session and OS permissions
and are not exercised here.
"""

import contextlib
import datetime as dt
import io
import os
import sqlite3
import unittest
from queue import Queue
from unittest import mock

import support

try:
    from sourcerer import capture
except Exception:  # pragma: no cover - e.g. no display on Linux CI
    capture = None
from sourcerer import config


@unittest.skipIf(capture is None, "capture module needs a desktop session")
class WorkerTest(support.TempDataDirTestCase):
    def run_jobs(self, jobs, **patches):
        notified = []
        defaults = dict(
            extract_published=mock.Mock(return_value=(dt.datetime(2024, 3, 14, 8, 30, tzinfo=dt.timezone.utc), 0.95, [])),
            fetch_full_text=mock.Mock(return_value="Full article text " * 300),
            extract_title_from_url=mock.Mock(return_value="Title A"),
            summarize_text=mock.Mock(side_effect=lambda t: f"SUMMARY(len={len(t)})"),
            notify=mock.Mock(side_effect=lambda a, b: notified.append(b)),
        )
        defaults.update(patches)
        with contextlib.ExitStack() as stack:
            if "GROQ_API_KEY" not in os.environ:
                stack.enter_context(mock.patch.dict("os.environ", {"GROQ_API_KEY": "test-key"}))
            for name, value in defaults.items():
                stack.enter_context(mock.patch.object(capture, name, value))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            capture.start_worker()
            for job in jobs:
                capture.task_q.put(job)
            capture.task_q.join()
        with sqlite3.connect(config.db_path()) as conn:
            rows = conn.execute("SELECT url, title, published, highlight, summary, tag_path, tags FROM snippets").fetchall()
        return rows, notified, defaults

    def test_job_is_enriched_and_stored(self):
        rows, notified, mocks = self.run_jobs([{"url": "https://example.org/a", "highlight": "hl", "tag": "Research/ML"}])
        self.assertEqual(rows, [("https://example.org/a", "Title A", "2024-03-14", "hl", "SUMMARY(len=3000)", "Research/ML", "")])
        mocks["summarize_text"].assert_called_once()
        self.assertEqual(len(notified), 1)

    def test_without_api_key_snippet_is_saved_without_summary(self):
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": ""}), \
                mock.patch("sourcerer.llm.Groq") as groq:
            rows, notified, _ = self.run_jobs([{"url": "https://example.org/a", "highlight": "hl", "tag": ""}],
                                              summarize_text=capture.summarize_text)
        groq.assert_not_called()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][4], "")
        self.assertEqual(len(notified), 1)

    def test_summary_error_does_not_lose_the_snippet(self):
        rows, _, _ = self.run_jobs([{"url": "https://example.org/a", "highlight": "hl", "tag": ""}],
                                   summarize_text=mock.Mock(side_effect=RuntimeError("rate limited")))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][4], "")

    def test_undated_page_and_empty_text(self):
        rows, _, mocks = self.run_jobs(
            [{"url": "https://example.org/b", "highlight": "hl", "tag": ""}],
            extract_published=mock.Mock(return_value=(None, 0.0, [])),
            fetch_full_text=mock.Mock(return_value=""),
        )
        self.assertEqual(rows[0][2], " ")
        self.assertEqual(rows[0][4], "")
        mocks["summarize_text"].assert_not_called()


@unittest.skipIf(capture is None, "capture module needs a desktop session")
class ListenerTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, capture, "active", capture.active)
        self.addCleanup(setattr, capture, "_last_event_ts", capture._last_event_ts)

    def test_hotkey_toggles_mode(self):
        capture.active = False
        with mock.patch.object(capture, "notify") as notify:
            capture.on_hotkey_toggle()
            self.assertTrue(capture.active)
            capture.on_hotkey_toggle()
            self.assertFalse(capture.active)
        self.assertEqual(notify.call_count, 2)

    def test_mouse_release_queues_job_with_debounce(self):
        q = Queue()
        times = iter([100.0, 100.1, 100.5, 101.0])
        with mock.patch.object(capture, "task_q", q), \
                mock.patch.object(capture, "notify") as notify, \
                mock.patch.object(capture, "copy_selection", side_effect=["one", "two", ""]), \
                mock.patch.object(capture, "get_active_url", return_value="https://example.org/x"), \
                mock.patch.object(capture, "read_active_tag", return_value="Tag/A"), \
                mock.patch.object(capture.time, "time", side_effect=lambda: next(times)), \
                mock.patch.object(capture.time, "sleep"):
            capture.active = True
            capture._last_event_ts = 0.0
            capture.on_mouse_release(0, 0, None, True)   # button press: ignored
            capture.on_mouse_release(0, 0, None, False)  # captured
            capture.on_mouse_release(0, 0, None, False)  # within 0.2 s: ignored
            capture.on_mouse_release(0, 0, None, False)  # captured
            capture.on_mouse_release(0, 0, None, False)  # nothing selected
            capture.active = False
            capture.on_mouse_release(0, 0, None, False)  # inactive: ignored
        jobs = [q.get() for _ in range(q.qsize())]
        self.assertEqual([j["highlight"] for j in jobs], ["one", "two"])
        self.assertEqual(jobs[0], {"url": "https://example.org/x", "highlight": "one", "tag": "Tag/A"})
        notify.assert_called_once()


@unittest.skipIf(capture is None, "capture module needs a desktop session")
class WindowsUrlTest(unittest.TestCase):
    def active_url(self, clipboard_values):
        with mock.patch.object(capture.sys, "platform", "win32"), \
                mock.patch.object(capture, "pyautogui") as gui, \
                mock.patch.object(capture.pyperclip, "paste", side_effect=clipboard_values), \
                mock.patch.object(capture.pyperclip, "copy") as copy, \
                mock.patch.object(capture.time, "sleep"):
            url = capture.get_active_url()
        return url, gui, copy

    def test_reads_address_bar_and_restores_clipboard(self):
        url, gui, copy = self.active_url(["previous clipboard", "https://example.org/page"])
        self.assertEqual(url, "https://example.org/page")
        gui.hotkey.assert_any_call("ctrl", "l")
        copy.assert_called_once_with("previous clipboard")

    def test_returns_empty_string_when_no_url_found(self):
        url, gui, copy = self.active_url(["previous clipboard", "not a url", "", "still not"])
        self.assertEqual(url, "")
        copy.assert_called_once_with("previous clipboard")


@unittest.skipIf(capture is None, "capture module needs a desktop session")
class NotifyTest(unittest.TestCase):
    def test_macos_passes_text_as_arguments(self):
        with mock.patch.object(capture.sys, "platform", "darwin"), \
                mock.patch.object(capture.subprocess, "run") as run:
            capture.notify("Snippet Listener", 'He said "hi" \\ bye')
        args = run.call_args.args[0]
        self.assertEqual(args[0], "osascript")
        self.assertEqual(args[-2:], ["Snippet Listener", 'He said "hi" \\ bye'])
        self.assertFalse(any('"hi"' in a for a in args[:-2]))

    def test_saved_notification_has_no_emoji_shortcode(self):
        notified = []
        with mock.patch.object(capture, "notify", side_effect=lambda a, b: notified.append(b)), \
                mock.patch.object(capture, "extract_published", return_value=(None, 0.0, [])), \
                mock.patch.object(capture, "fetch_full_text", return_value=""), \
                mock.patch.object(capture, "extract_title_from_url", return_value="T"), \
                mock.patch.object(capture.db, "connect"), mock.patch.object(capture.db, "insert_snippet"), \
                contextlib.redirect_stdout(io.StringIO()):
            capture.start_worker()
            capture.task_q.put({"url": "https://example.org/a", "highlight": "hl", "tag": ""})
            capture.task_q.join()
        self.assertEqual(notified, ["Snippet saved"])

    def test_windows_falls_back_to_beep_and_print(self):
        winsound = mock.Mock()
        with mock.patch.object(capture.sys, "platform", "win32"), \
                mock.patch.dict("sys.modules", {"winotify": None, "winsound": winsound}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            capture.notify("Title", "Text")
        winsound.Beep.assert_called_once_with(1000, 180)
        self.assertIn("[NOTIFY] Title: Text", out.getvalue())


if __name__ == "__main__":
    unittest.main()
