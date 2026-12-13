import os
import sqlite3
import subprocess
import sys

import support


class SeedScriptTest(support.TempDataDirTestCase):
    def run_script(self, *args):
        return subprocess.run([sys.executable, support.SEED_SCRIPT, *args], capture_output=True, text=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})

    def test_seeds_fictional_rows(self):
        result = self.run_script("--data-dir", "demo", "--fixed")
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(os.path.join("demo", "knowledge.db")) as conn:
            urls = [r[0] for r in conn.execute("SELECT url FROM snippets")]
        self.assertEqual(len(urls), 5)
        self.assertTrue(all(u.split("/")[2].split(".")[0] == "example" for u in urls))

    def test_refuses_existing_database(self):
        os.makedirs("real")
        with sqlite3.connect(os.path.join("real", "knowledge.db")) as conn:
            conn.execute("CREATE TABLE snippets (id INTEGER PRIMARY KEY, url TEXT)")
            conn.execute("INSERT INTO snippets (url) VALUES ('https://private.example/x')")
        result = self.run_script("--data-dir", "real")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Refusing", result.stderr)
        with sqlite3.connect(os.path.join("real", "knowledge.db")) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM snippets").fetchone()[0], 1)

    def test_data_dir_is_required(self):
        self.assertNotEqual(self.run_script().returncode, 0)
        self.assertFalse(os.path.exists("knowledge_store"))


if __name__ == "__main__":
    import unittest
    unittest.main()
