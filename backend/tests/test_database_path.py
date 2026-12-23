"""Regression tests for the application database path resolution.

Ensures the configured SQLite database path is absolute, stable regardless of
the process working directory, and always points at ``backend/smartq.db`` —
the database that holds the provisioned accounts — rather than a CWD-relative
``./smartq.db`` that could resolve to an empty or divergent file.
"""

import os
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _import_database():
    import importlib
    import sys

    backend_root = str(BACKEND_DIR)
    if backend_root not in sys.path:
        sys.path.insert(0, backend_root)
    import app.database as db

    return importlib.reload(db)


class DatabasePathTests(unittest.TestCase):
    """Verify DATABASE_URL is an app-relative absolute path to backend/smartq.db."""

    def test_database_url_is_absolute_and_app_relative(self):
        db = _import_database()
        self.assertTrue(db.DATABASE_URL.startswith("sqlite:///"))
        path = Path(db.DATABASE_URL.removeprefix("sqlite:///"))
        self.assertTrue(path.is_absolute(), "DATABASE_URL must be an absolute path")
        self.assertEqual(path.name, "smartq.db", "DATABASE_URL must point at smartq.db")
        self.assertEqual(
            path.parent.name,
            "backend",
            "DATABASE_URL must resolve inside the backend directory",
        )
        self.assertEqual(path.resolve(), BACKEND_DIR / "smartq.db")

    def test_database_url_is_not_cwd_relative(self):
        db = _import_database()
        self.assertNotIn("smartq.db", os.getcwd() or "", msg="sanity")
        self.assertNotIn("./smartq.db", db.DATABASE_URL)
        self.assertNotIn(r".\smartq.db", db.DATABASE_URL)

    def test_database_url_stable_across_chdir(self):
        db = _import_database()
        previous_cwd = os.getcwd()
        try:
            os.chdir(BACKEND_DIR.parent)
            db2 = _import_database()
            self.assertEqual(db2.DATABASE_URL, db.DATABASE_URL)
            self.assertEqual(
                Path(db2.DATABASE_URL.removeprefix("sqlite:///")),
                BACKEND_DIR / "smartq.db",
            )
        finally:
            os.chdir(previous_cwd)
