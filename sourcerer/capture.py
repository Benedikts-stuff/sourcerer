"""Background capture listener.

A global hotkey (Ctrl+Cmd+K on macOS, Alt+Q elsewhere; see
:func:`hotkey_combo`) toggles *capture mode*. While it is active, every mouse
release copies the current text selection, reads the URL of the active browser
tab and the active tag, and queues a job. A worker thread enriches each job
(publication date, title, full text, optional LLM summary) and stores it.
"""

import os
import subprocess
import sys
import time
from contextlib import closing
from queue import Queue
from threading import Event, Thread
from typing import Any, Dict, Optional

import pyautogui
import pyperclip
from pynput import keyboard, mouse

from sourcerer import db
from sourcerer.dates import extract_published
from sourcerer.llm import summaries_enabled, summarize_text
from sourcerer.tags import read_active_tag
from sourcerer.web import extract_title_from_url, fetch_full_text

#: Environment variable overriding the capture hotkey (pynput syntax, e.g. "<ctrl>+<shift>+k").
HOTKEY_ENV = "SOURCERER_HOTKEY"
#: Default hotkeys. pynput does not swallow the keys, so the focused app sees them
#: too: they must not be bound in browsers or the OS (Cmd+Q, used before on macOS,
#: quit the browser). Option is avoided on macOS because it changes the typed
#: character, which pynput would then not match.
DEFAULT_HOTKEY_MACOS = "<ctrl>+<cmd>+k"
DEFAULT_HOTKEY_OTHER = "<alt>+q"

#: Characters of article text sent to the LLM.
LLM_INPUT_CHARS = 3000
#: Mouse releases closer together than this (seconds) are ignored.
DEBOUNCE_S = 0.2


# ---------------------------------------------------------------- clipboard / browser

def copy_selection() -> str:
    """Copy the current selection via the system shortcut and return it."""
    if sys.platform == "darwin":
        pyautogui.hotkey("command", "c")
    else:
        pyautogui.hotkey("ctrl", "c")
    time.sleep(0.05)
    return (pyperclip.paste() or "").strip()


def get_active_url() -> str:
    """URL of the active browser tab.

    macOS: asks Google Chrome, then Safari via AppleScript ('' if neither answers).
    Windows: focuses the address bar (Ctrl+L), copies it and restores the clipboard
    ('' if no http(s) URL could be read).
    """
    if sys.platform == "darwin":
        scripts = [
            # Google Chrome
            r'''
            tell application "Google Chrome"
                if (count of windows) > 0 and (count of tabs of front window) > 0 then
                    return URL of active tab of front window
                end if
            end tell
            ''',
            # Safari
            r'''
            tell application "Safari"
                if (count of windows) > 0 then
                    return URL of current tab of front window
                end if
            end tell
            '''
        ]
        for scpt in scripts:
            try:
                out = subprocess.check_output(["osascript", "-e", scpt], text=True).strip()
                if out and out.startswith("http"):
                    return out
            except subprocess.CalledProcessError:
                pass
        return ""
    else:
        backup = pyperclip.paste()
        url = ""
        try:
            for _ in range(3):
                pyautogui.hotkey("ctrl", "l")
                time.sleep(0.12)
                pyautogui.hotkey("ctrl", "c")
                time.sleep(0.10)

                candidate = (pyperclip.paste() or "").strip()
                if candidate and candidate.startswith("http"):
                    url = candidate
                    break

                time.sleep(0.15)
        finally:
            pyautogui.press("esc")
            pyautogui.press("esc")
            if backup is not None:
                pyperclip.copy(backup)

        return url


_MACOS_NOTIFY_SCRIPT = [
    "-e", "on run argv",
    "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
    "-e", "end run",
]


def notify(title: str, text: str) -> None:
    """Show a desktop notification (falls back to printing)."""
    system = sys.platform
    if system == "darwin":
        # Title and text are passed as arguments, so quotes need no escaping.
        subprocess.run(["osascript", *_MACOS_NOTIFY_SCRIPT, title, text])
    elif system.startswith("win"):
        try:
            from winotify import Notification, audio
            toast = Notification(app_id="Sourcerer", title=title, msg=text, duration="short")
            toast.set_audio(audio.Default, loop=False)
            toast.show()
        except Exception:
            try:
                import winsound
                winsound.Beep(1000, 180)
            except Exception:
                pass
            print(f"[NOTIFY] {title}: {text}")
    else:
        try:
            subprocess.run(["notify-send", title, text])
        except Exception:
            print(f"[NOTIFY] {title}: {text}")


# ---------------------------------------------------------------- worker

task_q: "Queue[Optional[Dict[str, Any]]]" = Queue(maxsize=100)
_worker_thread: Optional[Thread] = None


def worker() -> None:
    """Process queued capture jobs until a ``None`` job is received."""
    while True:
        job = task_q.get()
        if job is None:
            break
        try:
            url = job["url"]
            highlight = job["highlight"]
            tag = job["tag"]

            publ = (extract_published(url)[0])
            published = " "
            if hasattr(publ, "date"):
                published = publ.date()

            print("published:  ", published)
            full_text = fetch_full_text(url) if url else ""
            title = extract_title_from_url(url) if url else ""
            llm_input = (full_text or "")[:LLM_INPUT_CHARS].rstrip()
            summary = summarize_safely(llm_input) if (summaries_enabled() and llm_input) else ""
            with closing(db.connect()) as conn:
                db.insert_snippet(conn, url, title, published, highlight, summary, tag, "")
            notify("Snippet Listener", "Snippet saved")
        except Exception as e:
            print(f"[WORKER ERROR] {e!r}")
        finally:
            task_q.task_done()


def summarize_safely(text: str) -> str:
    """LLM summary of ``text``; '' if the request fails (the snippet is saved anyway)."""
    try:
        return summarize_text(text)
    except Exception as e:
        print(f"[SUMMARY ERROR] {e!r}")
        return ""


def start_worker() -> Thread:
    """Start the background worker thread (once)."""
    global _worker_thread
    if _worker_thread is None or not _worker_thread.is_alive():
        _worker_thread = Thread(target=worker, daemon=True)
        _worker_thread.start()
    return _worker_thread


# ---------------------------------------------------------------- input listeners

active = False
stop_event = Event()
_last_event_ts = 0.0


def on_hotkey_toggle() -> None:
    """Toggle capture mode and announce the new state."""
    global active
    active = not active
    state = "on" if active else "off"
    notify("Snippet Listener", f"Capture mode {state}")


def on_mouse_release(x: int, y: int, button: Any, pressed: bool) -> None:
    """pynput mouse callback: capture the selection on button release while active."""
    if pressed:
        return
    global _last_event_ts

    try:
        if not active:
            return

        now = time.time()
        if now - _last_event_ts < DEBOUNCE_S:
            return
        _last_event_ts = now

        highlight = copy_selection()
        time.sleep(0.08)
        if not highlight:
            notify("Snippet Listener", "No text selected.")
            return

        url = get_active_url()

        tag = read_active_tag()

        task_q.put_nowait({"url": url, "highlight": highlight, "tag": tag})

    except Exception as e:
        print(f"[LISTENER ERROR] {e!r}")


def hotkey_combo() -> str:
    """Capture hotkey in pynput syntax: ``$SOURCERER_HOTKEY`` or the platform default.

    Raises:
        SystemExit: if the override cannot be parsed by pynput.
    """
    combo = os.environ.get(HOTKEY_ENV, "").strip()
    if not combo:
        return DEFAULT_HOTKEY_MACOS if sys.platform == "darwin" else DEFAULT_HOTKEY_OTHER
    try:
        keyboard.HotKey.parse(combo)
    except ValueError as e:
        raise SystemExit(f"Invalid {HOTKEY_ENV} {combo!r}: {e}") from e
    return combo


def describe_hotkey(combo: str) -> str:
    """Human-readable form of a pynput hotkey, e.g. ``Ctrl+Cmd+K``."""
    return "+".join(part.strip("<>").capitalize() for part in combo.split("+"))


def run() -> None:
    """Start the worker, the global hotkey and the mouse listener; block until stopped."""
    start_worker()
    hotkey = keyboard.GlobalHotKeys({hotkey_combo(): on_hotkey_toggle})
    hotkey.start()

    with mouse.Listener(on_click=on_mouse_release) as m_listener:
        try:
            while not stop_event.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            m_listener.stop()
            hotkey.stop()


def main() -> None:
    """Command-line entry point."""
    shortcut = describe_hotkey(hotkey_combo())
    print(f"Snippet Listener started. {shortcut} toggles capture mode.")
    if not summaries_enabled():
        print("GROQ_API_KEY is not set: snippets are saved without LLM summaries.")
    notify("Snippet Listener", f"Started. Press {shortcut} to turn capture mode on or off.")
    run()
