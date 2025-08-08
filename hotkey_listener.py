#!/usr/bin/env python3
import os, time, json, sqlite3, subprocess
from threading import Event
from groq import Groq
import pyperclip
from pynput import keyboard, mouse  # macOS: braucht Bedienungshilfen-Freigabe (Systemeinstellungen)
import trafilatura
from datetime import datetime
import re, requests
from bs4 import BeautifulSoup

# === Pfade / DB ===
ROOT_DIR = os.path.abspath("knowledge_store")
DB_PATH = os.path.join(ROOT_DIR, "knowledge.db")
ACTIVE_TAG_FILE = os.path.join(ROOT_DIR, "active_tag.json")
API_KEY = os.getenv('API_KEY')

# === LLM optional ===
USE_LLM = True  # auf True setzen und summarize_text() implementieren, wenn du willst
def build_prompt(text: str) -> str:
    prompt= f"""Du erhältst einen Artikel von einer Webseite. Viele Leute vergessen schnell worum es in dem Artikel ging da er zu lang ist.
                Fasse den Artikel in 3 bis maximal 5 kurzen Sätzen zusammen. Gebe sonst keine weiteren Informationen oder Erklärungen. 
                Gebe nur die Zusammenfassung zurück und nichts anderes.
                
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
                    "Fasse den Text in 3 bis maximal 5 kurzen Sätzen zusammen. "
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

def extract_title_from_url(url: str, llm_output=None) -> str:
    # 1) Roh-HTML laden
    try:
        html = requests.get(url, timeout=10).text
    except Exception:
        html = None

    # 2) H1 bevorzugen
    if html:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        if h1:
            t = h1.get_text(" ", strip=True)
            if t:
                return t

        # 3) Fallback: <title>
        if soup.title and soup.title.string:
            t = soup.title.string.strip()
            if t:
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

def insert_snippet(url, title, highlight, summary, tag_path):
    conn = get_conn()
    conn.execute(
        "INSERT INTO snippets (url, title, highlight, summary, tag_path, tags, created) VALUES (?,?,?,?,?,?,?)",
        (url, title, highlight, summary, tag_path, "", datetime.now()),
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

# === macOS: aktive Browser-URL holen (Chrome & Safari) ===
def get_active_url() -> str:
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
    subprocess.run([
        "osascript", "-e",
        f'display notification "{text}" with title "{title}"'
    ])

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

def on_mouse_release(x, y, button, pressed):
    # Wir triggern nur beim Loslassen (released)
    if pressed:
        return
    global active, waiting_for_mouse
    if not active:
        return
    # Nach Loslassen: markierten Text kopieren und speichern
    time.sleep(0.05)
    # ⌘+C simulieren via AppleScript (zuverlässig auf macOS)
    subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "c" using {command down}'])
    time.sleep(0.05)
    highlight = (pyperclip.paste() or "").strip()
    if not highlight:
        notify("Snippet Listener", "Kein markierter Text gefunden.")
        return
    url = get_active_url()
    full_text = fetch_full_text(url) if url else ""
    title = extract_title_from_url(url)
    summary = summarize_text(full_text) if (USE_LLM and full_text) else ""
    tag = read_active_tag()

    insert_snippet(url, title, highlight, summary, tag)
    notify("Snippet Listener", "Snippet gespeichert ✅")

    # nur ein Capture pro Aktivierung? Optional: aktiv lassen
    # waiting_for_mouse = False  # wenn nur einmalig gewünscht

def run():
    # Hotkey: Shift+W toggelt (empfohlen, weil Ctrl+W Tabs schließt)
    hotkey = keyboard.GlobalHotKeys({
        '<shift>+w': on_hotkey_toggle,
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
    print("Snippet Listener gestartet. Shift+W toggelt den Modus.")
    notify("Snippet Listener", "Gestartet. Shift+W zum Aktivieren/Deaktivieren.")
    run()
