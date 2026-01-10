import sqlite3, os

ROOT_DIR = os.path.abspath("knowledge_store")
DB_PATH = os.path.join(ROOT_DIR, "knowledge.db")

conn = sqlite3.connect(DB_PATH)
try:
    conn.execute("ALTER TABLE snippets ADD COLUMN published TIMESTAMP;")
    print("Spalte 'published' hinzugefügt")
except Exception as e:
    print("Hinweis:", e)  # z.B. falls die Spalte schon existiert
finally:
    conn.commit()
    conn.close()