import os
import sys
import unittest
from unittest import mock

import support  # noqa: F401

try:
    from pynput import keyboard
    from sourcerer import capture
except Exception:  # pragma: no cover - e.g. no display on Linux CI
    capture = None


@unittest.skipIf(capture is None, "capture module needs a desktop session")
class HotkeyTest(unittest.TestCase):
    def combo(self, platform, env=None):
        with mock.patch.object(capture.sys, "platform", platform), \
                mock.patch.dict(os.environ, env or {}, clear=False):
            if env is None:
                os.environ.pop("SOURCERER_HOTKEY", None)
            return capture.hotkey_combo()

    def test_defaults(self):
        self.assertEqual(self.combo("darwin"), "<ctrl>+<cmd>+k")
        self.assertNotIn("+q", self.combo("darwin"))  # Cmd+Q quits the browser
        self.assertEqual(self.combo("win32"), "<alt>+q")
        self.assertEqual(self.combo("linux"), "<alt>+q")

    def test_environment_override(self):
        self.assertEqual(self.combo("darwin", {"SOURCERER_HOTKEY": "<ctrl>+<shift>+k"}), "<ctrl>+<shift>+k")

    def test_invalid_override_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.combo("darwin", {"SOURCERER_HOTKEY": "<nonsense>+"})

    def test_description(self):
        self.assertEqual(capture.describe_hotkey("<ctrl>+<cmd>+k"), "Ctrl+Cmd+K")
        self.assertEqual(capture.describe_hotkey("<alt>+q"), "Alt+Q")

    def test_default_combos_fire_only_with_all_keys(self):
        for platform in ("darwin", "win32"):
            combo = self.combo(platform)
            with self.subTest(combo):
                keys = keyboard.HotKey.parse(combo)
                fired = []
                hotkey = keyboard.HotKey(keys, lambda: fired.append(True))
                for key in keys[1:]:  # all but the first key
                    hotkey.press(key)
                self.assertEqual(fired, [])
                hotkey.press(keys[0])
                self.assertEqual(fired, [True])

    @unittest.skipUnless(sys.platform == "darwin", "macOS key event decoding")
    def test_macos_ctrl_cmd_k_event_decodes_to_k(self):
        import Quartz
        from pynput.keyboard._darwin import Listener
        event = Quartz.CGEventCreateKeyboardEvent(None, 40, True)  # virtual key 40 = K
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskCommand)
        # A real Ctrl+K event carries the control character U+000B, not "k".
        Quartz.CGEventKeyboardSetUnicodeString(event, 1, "\x0b")
        self.assertEqual(Quartz.CGEventKeyboardGetUnicodeString(event, 4, None, None)[1], "\x0b")
        listener = Listener()
        self.assertEqual(listener.canonical(listener._event_to_key(event)), keyboard.KeyCode.from_char("k"))


if __name__ == "__main__":
    unittest.main()
