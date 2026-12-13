"""Shared test helpers.

Importing this module puts the repository root on ``sys.path`` and points
``SOURCERER_DATA_DIR`` at a throw-away directory, so no test can ever read or
write a real ``knowledge_store/``.
"""

import atexit
import os
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO_ROOT, "tests", "fixtures")
MAIN_SCRIPT = os.path.join(REPO_ROOT, "main.py")
SEED_SCRIPT = os.path.join(REPO_ROOT, "scripts", "seed_demo_db.py")

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

_SESSION_DIR = tempfile.mkdtemp(prefix="sourcerer-tests-")
atexit.register(shutil.rmtree, _SESSION_DIR, True)
os.environ["SOURCERER_DATA_DIR"] = os.path.join(_SESSION_DIR, "data")


def read_fixture(name: str) -> str:
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


class TempDataDirTestCase(unittest.TestCase):
    """Runs each test in a fresh temporary working and data directory."""

    def setUp(self) -> None:
        super().setUp()
        self._tmp = tempfile.mkdtemp(prefix="sourcerer-test-")
        self._old_cwd = os.getcwd()
        self._old_env = os.environ.get("SOURCERER_DATA_DIR")
        self.data_dir = os.path.join(self._tmp, "data")
        os.environ["SOURCERER_DATA_DIR"] = self.data_dir
        os.chdir(self._tmp)

        from sourcerer import config
        resolved = os.path.realpath(config.data_dir())
        assert not resolved.startswith(os.path.realpath(REPO_ROOT)), resolved

    def tearDown(self) -> None:
        os.chdir(self._old_cwd)
        if self._old_env is None:
            os.environ.pop("SOURCERER_DATA_DIR", None)
        else:
            os.environ["SOURCERER_DATA_DIR"] = self._old_env
        shutil.rmtree(self._tmp, ignore_errors=True)
        super().tearDown()

    def seed_demo(self) -> str:
        """Seed the fictional demo rows (fixed dates) into this test's data dir."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("seed_demo_db", SEED_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.seed(self.data_dir, fixed=True)
