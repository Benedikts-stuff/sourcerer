#!/usr/bin/env python3
import os, time, json, sqlite3, subprocess
import urllib
from threading import Event
from groq import Groq
import pyperclip
from pynput import keyboard, mouse  # macOS: braucht Bedienungshilfen-Freigabe (Systemeinstellungen)
import trafilatura
from datetime import datetime
import re, requests
from bs4 import BeautifulSoup
import pyautogui
#pyautogui.PAUSE = 0.02
import sys
import pygetwindow as gw
from urllib.parse import urlparse
from queue import Queue
from threading import Thread
import time
from extract_date import extract_published

try:
    from win10toast import ToastNotifier
except Exception:
    ToastNotifier = None

# === Pfade / DB ===
ROOT_DIR = os.path.abspath("knowledge_store")
DB_PATH = os.path.join(ROOT_DIR, "knowledge.db")
ACTIVE_TAG_FILE = os.path.join(ROOT_DIR, "active_tag.json")
API_KEY = '***REMOVED***' #os.getenv('API_KEY')
print(API_KEY)

# === LLM optional ===
USE_LLM = True  # auf True setzen und summarize_text() implementieren, wenn du willst
def build_prompt(text: str) -> str:
    prompt= f"""Du erhältst einen Artikel von einer Webseite. Viele Leute vergessen schnell worum es in dem Artikel ging da er zu lang ist.
                Fasse den Artikel in 3 bis maximal 5 kurzen Sätzen zusammen. Gebe sonst keine weiteren Informationen oder Erklärungen. 
                Gebe nur die Zusammenfassung auf Deutsch zurück und nichts anderes.
                
                Das ist der Artikel:
                
                {text.strip()}
            """

    return prompt

def summarize_text(txt: str) -> str:
    client = Groq(api_key=API_KEY)
    prompt = build_prompt(txt)
    chat_completion = client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": (
                    "Du bist sehr schlau und kannst daher Texte sher kurz und prägnant zusammenfassen. "
                    "Du bekommst Texte von websiten bei denen User oft vergessen worum es in dem Artikel der Seite ging "
                    "Fasse den Text in 3 bis maximal 5 kurzen Sätzen auf Deutsch zusammen. "
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        model="llama-3.3-70b-versatile"
    )

    return chat_completion.choices[0].message.content

def build_title_prompt(text: str) -> str:
    prompt = f"""Du erhältst eine Zusammenfassung eines Artikels von einer Webseite. 
                Damit Leute schnell verstehen worum es in dem Artikel geht, sollst du einen prägnanten Titel generieren. 
                Gebe sonst keine weiteren Informationen oder Erklärungen. 
                Gebe nur die Zusammenfassung zurück und nichts anderes.

                Das ist worum es in dem Artikel geht:

                {text.strip()}
            """

    return prompt

def build_title(llm_output: str) -> str:
    client = Groq(api_key=API_KEY)
    prompt = build_title_prompt(llm_output)
    chat_completion = client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": (
                    "Du bist sehr schlau und kannst daher Texte sehr schnell verstehen und Titel generieren. "
                    "Du bekommst Texte von Webseiten, die du in einen prägnanten Titel umwandeln sollst. "
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        model="llama3-70b-8192"
    )

    return chat_completion.choices[0].message.content

def build_headers(url: str, ua: str | None = None) -> dict:
    o = urlparse(url)
    referer = f"{o.scheme}://{o.netloc}/"
    return {
        "User-Agent": ua or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/127.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
        # 'br' nur senden, wenn du Brotli-Decode installiert hast
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Referer": referer,
        "DNT": "1",
    }

def extract_title_from_url(url: str, llm_output=None) -> str:

    # 1) Roh-HTML laden
    headers = build_headers(url)

    try:
        print("URL ", url)
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        html = resp.text
    except Exception:
        html = None

    # 2) H1 bevorzugen
    if html:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        if h1:
            t = h1.get_text(" ", strip=True)
            print("Title h1", t)
            if t:
                return t

        # 3) Fallback: <title>
        if soup.title and soup.title.string:
            t = soup.title.string.strip()
            if t:
                print("Title <>", t)
                return t
        # 4) Fallback: URL selbst
        if llm_output:
            return build_title(llm_output)

# === DB Helpers ===
SCHEMA = """
CREATE TABLE IF NOT EXISTS snippets (
    id INTEGER PRIMARY KEY,
    url TEXT,
    title TEXT,
    published TIMESTAMP,
    highlight TEXT,
    summary TEXT,
    tag_path TEXT,
    tags TEXT,
    created TIMESTAMP
);
"""

def get_conn():
    os.makedirs(ROOT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(SCHEMA)
    conn.commit()
    return conn

def insert_snippet(url, title, published, highlight, summary, tag_path):
    conn = get_conn()
    conn.execute(
        "INSERT INTO snippets (url, title, published, highlight, summary, tag_path, tags, created) VALUES (?,?,?,?,?,?,?,?)",
        (url, title, published, highlight, summary, tag_path, "", datetime.now()),
    )
    conn.commit()
    conn.close()

# === aktiven Tag lesen ===
def read_active_tag() -> str:
    try:
        with open(ACTIVE_TAG_FILE, "r") as f:
            return (json.load(f).get("active_tag") or "").strip("/")
    except Exception:
        return ""

def copy_selection() -> str:
    if sys.platform == "darwin":
        pyautogui.hotkey("command", "c")
    else:
        pyautogui.hotkey("ctrl", "c")
    time.sleep(0.05)
    return (pyperclip.paste() or "").strip()

def make_highlight_link(url: str, highlight: str) -> str:
    frag = urllib.parse.quote(highlight)
    return f"{url}#:~:text={frag}"

# === macOS: aktive Browser-URL holen (Chrome & Safari) ===
def get_active_url() -> str:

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
        url = "www.google.com"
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

# === Volltext der Seite holen ===
def fetch_full_text(url: str) -> str:
    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return ""
        extracted = trafilatura.extract(downloaded, include_comments=False, include_tables=False) or ""
        return extracted
    except Exception:
        return ""


# === Signal/Feedback (macOS Notification) ===
def notify(title: str, text: str):
    # einfache Notification ohne extra Paket
    system = sys.platform
    if system == "darwin":
        subprocess.run([
            "osascript", "-e",
            f'display notification "{text}" with title "{title}"'
        ])
    elif system.startswith("win"):
        try:
            from winotify import Notification, audio
            toast =Notification(app_id="Sourcerer", title=title, msg=text, duration="short")
            toast.set_audio(audio.Default, loop=False)
            toast.show()
        except Exception:
            try:
                import windsound; windsound.Beep(1000,180)
            except Exception:
                pass
            print(f"[NOTIFY] {title}: {text}")
    else:
        try:
            subprocess.run(["notify-send", title, text])
        except Exception:
            print(f"[NOTIFY] {title}: {text}")


# === Toggle-Logik ===
active = False
waiting_for_mouse = False
stop_event = Event()

def on_hotkey_toggle():
    global active, waiting_for_mouse
    active = not active
    waiting_for_mouse = active
    state = "aktiv" if active else "inaktiv"
    notify("Snippet Listener", f"Modus {state}")

# Job-Queue + Worker starten
task_q = Queue(maxsize=100)
def worker():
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
            # SCHWER: Scrape, Titel, LLM, DB
            full_text = fetch_full_text(url) if url else ""
            title = extract_title_from_url(url) if url else ""
            llm_input = (full_text or "")[:3000].rstrip()
            summary = summarize_text(llm_input) if (USE_LLM and llm_input) else ""
            insert_snippet(url, title, published, highlight, summary, tag)  # eigene DB-Conn inside!
            notify("Snippet Listener", "Snippet gespeichert :white_check_mark:")
        except Exception as e:
            print(f"[WORKER ERROR] {e!r}")
        finally:
            task_q.task_done()

bg = Thread(target=worker, daemon=True)
bg.start()

# optional: Anti-Doppeltrigger (Debounce)
_last_event_ts = 0

def on_mouse_release(x, y, button, pressed):
    if pressed:
        return
    global active, _last_event_ts

    try:
        if not active:
            return

        # Doppel-Trigger in <200ms filtern
        now = time.time()
        if now - _last_event_ts < 0.2:
            return
        _last_event_ts = now

        # 1) markierten Text holen (schnell)
        highlight = copy_selection()
        time.sleep(0.08)
        if not highlight:
            notify("Snippet Listener", "Kein markierter Text gefunden.")
            return


        # 2) URL holen (schnell)
        url = get_active_url()

        # 3) aktiven Tag lesen (schnell)

        tag = read_active_tag()

        # 4) Job in Queue → Worker macht den Rest (scrape/LLM/DB)
        task_q.put_nowait({"url": url, "highlight": highlight, "tag": tag})

        # (Optional) Sofortiges, kurzes Feedback, damit es „snappy“ wirkt
        # notify("Snippet Listener", "Verarbeitung gestartet …")
    except Exception as e:
        print(f"[LISTENER ERROR] {e!r}")

def run():
    # Hotkey: Shift+W toggelt (empfohlen, weil Ctrl+W Tabs schließt)
    if sys.platform == "darwin":
        hotkey = keyboard.GlobalHotKeys({
            '<cmd>+q': on_hotkey_toggle,
        })
        hotkey.start()
    else:
        hotkey = keyboard.GlobalHotKeys({
            '<alt>+q': on_hotkey_toggle,
        })
        hotkey.start()

    # Maus-Listener
    with mouse.Listener(on_click=on_mouse_release) as m_listener:
        try:
            while not stop_event.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            m_listener.stop()
            hotkey.stop()

if __name__ == "__main__":
    print("Snippet Listener gestartet. Alt+q toggelt den Modus.")
    notify("Snippet Listener", "Gestartet. Alt+q zum Aktivieren/Deaktivieren.")
    run()

