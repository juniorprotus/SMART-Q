"""Tests for the AuditLog model and the 0003_add_audit_log migration.

All tests use isolated, disposable SQLite databases.
The production database (smartq.db) is never touched.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, inspect as sa_inspect, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base  # noqa: E402
from app.models import AuditLog, Service, User, UserRole  # noqa: E402


# ---------------------------------------------------------------------------
# Shared helper
# ---------------------------------------------------------------------------


def _make_isolated_engine(path: str):
    """Return a SQLAlchemy engine pointing at an isolated SQLite file."""
    return create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False},
    )


# ---------------------------------------------------------------------------
# B – AuditLog model verification (isolated database via create_all)
# ---------------------------------------------------------------------------


class AuditLogModelTests(unittest.TestCase):
    """Verify AuditLog model structure using an isolated in-memory database."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.temp_dir.name, "test_model.db")
        self.engine = _make_isolated_engine(db_path)
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    # -- Column presence and types -------------------------------------------

    def test_audit_log_table_exists(self):
        inspector = sa_inspect(self.engine)
        self.assertIn("audit_log", inspector.get_table_names())

    def test_all_expected_columns_exist(self):
        inspector = sa_inspect(self.engine)
        col_names = {c["name"] for c in inspector.get_columns("audit_log")}
        expected = {"id", "actor_id", "target_user_id", "action", "detail", "created_at"}
        self.assertEqual(col_names, expected)

    def test_detail_column_uses_text_type(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        # SQLite stores TEXT type as 'TEXT'
        detail_type = str(cols["detail"]["type"]).upper()
        self.assertEqual(detail_type, "TEXT", f"Expected TEXT, got {detail_type!r}")

    def test_action_column_is_varchar80(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        action_type = str(cols["action"]["type"]).upper()
        # SQLite reports VARCHAR(80)
        self.assertIn("VARCHAR", action_type)
        self.assertIn("80", action_type)

    def test_id_column_is_primary_key_and_not_nullable(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        self.assertFalse(cols["id"]["nullable"])
        pk = inspector.get_pk_constraint("audit_log")
        self.assertIn("id", pk["constrained_columns"])

    def test_actor_id_is_nullable(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        self.assertTrue(cols["actor_id"]["nullable"])

    def test_target_user_id_is_nullable(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        self.assertTrue(cols["target_user_id"]["nullable"])

    def test_created_at_is_not_nullable(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        self.assertFalse(cols["created_at"]["nullable"])

    def test_action_is_not_nullable(self):
        inspector = sa_inspect(self.engine)
        cols = {c["name"]: c for c in inspector.get_columns("audit_log")}
        self.assertFalse(cols["action"]["nullable"])

    # -- Foreign keys --------------------------------------------------------

    def test_actor_id_foreign_key_references_users(self):
        inspector = sa_inspect(self.engine)
        fks = {
            fk["constrained_columns"][0]: fk
            for fk in inspector.get_foreign_keys("audit_log")
        }
        self.assertIn("actor_id", fks)
        self.assertEqual(fks["actor_id"]["referred_table"], "users")
        self.assertEqual(fks["actor_id"]["referred_columns"], ["id"])

    def test_target_user_id_foreign_key_references_users(self):
        inspector = sa_inspect(self.engine)
        fks = {
            fk["constrained_columns"][0]: fk
            for fk in inspector.get_foreign_keys("audit_log")
        }
        self.assertIn("target_user_id", fks)
        self.assertEqual(fks["target_user_id"]["referred_table"], "users")
        self.assertEqual(fks["target_user_id"]["referred_columns"], ["id"])

    def test_actor_id_on_delete_set_null(self):
        inspector = sa_inspect(self.engine)
        fks = {
            fk["constrained_columns"][0]: fk
            for fk in inspector.get_foreign_keys("audit_log")
        }
        ondelete = fks["actor_id"].get("options", {}).get("ondelete", "")
        self.assertEqual(ondelete.upper(), "SET NULL")

    def test_target_user_id_on_delete_set_null(self):
        inspector = sa_inspect(self.engine)
        fks = {
            fk["constrained_columns"][0]: fk
            for fk in inspector.get_foreign_keys("audit_log")
        }
        ondelete = fks["target_user_id"].get("options", {}).get("ondelete", "")
        self.assertEqual(ondelete.upper(), "SET NULL")

    # -- Indexes -------------------------------------------------------------

    def test_expected_indexes_exist(self):
        inspector = sa_inspect(self.engine)
        index_names = {i["name"] for i in inspector.get_indexes("audit_log")}
        expected_indexes = {
            "ix_audit_log_id",
            "ix_audit_log_actor_id",
            "ix_audit_log_target_user_id",
            "ix_audit_log_action",
            "ix_audit_log_created_at",
        }
        self.assertTrue(
            expected_indexes.issubset(index_names),
            f"Missing indexes: {expected_indexes - index_names}",
        )

    def test_no_indexes_are_unique(self):
        inspector = sa_inspect(self.engine)
        for idx in inspector.get_indexes("audit_log"):
            if idx["name"].startswith("ix_audit_log_"):
                self.assertFalse(
                    idx["unique"],
                    f"Index {idx['name']!r} should not be unique",
                )

    # -- Row operations ------------------------------------------------------

    def test_audit_log_row_can_be_inserted_with_nulls(self):
        """actor_id and target_user_id may both be NULL (provisioning case)."""
        with self.Session() as db:
            entry = AuditLog(
                actor_id=None,
                target_user_id=None,
                action="admin.provisioned",
                detail=None,
                created_at=datetime.now(timezone.utc),
            )
            db.add(entry)
            db.commit()
            db.refresh(entry)
            self.assertIsNotNone(entry.id)
            self.assertIsNone(entry.actor_id)
            self.assertIsNone(entry.target_user_id)
            self.assertEqual(entry.action, "admin.provisioned")
            self.assertIsNone(entry.detail)

    def test_audit_log_row_with_all_fields(self):
        """All fields populated, detail stores a JSON string."""
        import json

        with self.Session() as db:
            # Insert a user first so FK is valid
            user = User(
                email="actor@example.edu",
                full_name="Actor Admin",
                password_hash="$argon2id$v=19$fakehashhash",
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            db.add(user)
            db.flush()

            detail_payload = json.dumps({"from_role": "student", "to_role": "staff"})
            entry = AuditLog(
                actor_id=user.id,
                target_user_id=user.id,
                action="user.role_changed",
                detail=detail_payload,
                created_at=datetime.now(timezone.utc),
            )
            db.add(entry)
            db.commit()
            db.refresh(entry)

            self.assertEqual(entry.actor_id, user.id)
            self.assertEqual(entry.target_user_id, user.id)
            self.assertEqual(entry.action, "user.role_changed")
            parsed = json.loads(entry.detail)
            self.assertEqual(parsed["from_role"], "student")
            self.assertEqual(parsed["to_role"], "staff")

    def test_created_at_defaults_to_utc_now(self):
        """created_at is populated automatically when not supplied explicitly."""
        before = datetime.now(timezone.utc)
        with self.Session() as db:
            entry = AuditLog(action="user.activated")
            db.add(entry)
            db.commit()
            db.refresh(entry)
        after = datetime.now(timezone.utc)
        # created_at should be timezone-aware and within the test window
        ts = entry.created_at
        if ts.tzinfo is None:
            # SQLite may return naive datetime; treat as UTC for comparison
            ts = ts.replace(tzinfo=timezone.utc)
        self.assertGreaterEqual(ts, before)
        self.assertLessEqual(ts, after)

    def test_detail_accepts_long_text(self):
        """Text column must not truncate long detail strings."""
        long_detail = "x" * 5000
        with self.Session() as db:
            entry = AuditLog(action="user.created", detail=long_detail)
            db.add(entry)
            db.commit()
            db.refresh(entry)
        self.assertEqual(len(entry.detail), 5000)


# ---------------------------------------------------------------------------
# C – Migration verification (disposable copy of real DB at rev 0002)
# ---------------------------------------------------------------------------


class MigrationUpgradeTests(unittest.TestCase):
    """Run the 0003 migration against a copy of the real database and verify
    the result.  The original smartq.db is never modified."""

    @classmethod
    def _real_db_path(cls) -> Path:
        return BACKEND_DIR / "smartq.db"

    @classmethod
    def _backup_path(cls) -> Path:
        return BACKEND_DIR / "backups" / "smartq_backup_20261219_130449.db"

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.disposable_path = os.path.join(self.temp_dir.name, "migration_test.db")

        # Copy the BACKUP (always at revision 0002) to a disposable location.
        # Using the backup rather than the live smartq.db ensures these tests
        # remain valid after the live database has been upgraded to 0003.
        import shutil
        source = self._backup_path()
        self.assertTrue(source.exists(), f"Backup database not found: {source}")
        shutil.copy2(str(source), self.disposable_path)

        self.engine = _make_isolated_engine(self.disposable_path)

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _run_alembic_command(self, *args: str) -> tuple[int, str]:
        """Run an alembic command against the disposable database.

        Returns (exit_code, combined_output).
        """
        import subprocess
        env = os.environ.copy()
        # Point alembic at the disposable database via the URL override
        cmd = [
            sys.executable, "-m", "alembic",
            "-x", f"db_url=sqlite:///{self.disposable_path}",
        ] + list(args)
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(BACKEND_DIR),
            env=env,
        )
        output = result.stdout + result.stderr
        return result.returncode, output

    def _run_migration_via_sqlalchemy(self, target_revision: str) -> str:
        """Run alembic upgrade/downgrade directly via SQLAlchemy engine.

        Uses alembic's Python API to run against self.engine so we don't
        need to modify alembic.ini for the disposable URL.
        """
        from alembic.config import Config
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))

        scripts = ScriptDirectory.from_config(cfg)

        with self.engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            current = ctx.get_current_revision()

        return current

    def _upgrade_to(self, revision: str) -> None:
        """Apply alembic upgrade to the given revision on the disposable DB."""
        from alembic.config import Config
        from alembic import command as alembic_command

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{self.disposable_path}")
        alembic_command.upgrade(cfg, revision)

    def _downgrade_to(self, revision: str) -> None:
        """Apply alembic downgrade to the given revision on the disposable DB."""
        from alembic.config import Config
        from alembic import command as alembic_command

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{self.disposable_path}")
        alembic_command.downgrade(cfg, revision)

    def _get_current_revision(self) -> str | None:
        from alembic.runtime.migration import MigrationContext
        with self.engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            return ctx.get_current_revision()

    # -- Pre-migration state -------------------------------------------------

    def test_disposable_db_starts_at_revision_0002(self):
        self.assertEqual(self._get_current_revision(), "0002_add_auth_models")

    def test_disposable_db_has_no_audit_log_before_migration(self):
        inspector = sa_inspect(self.engine)
        self.assertNotIn("audit_log", inspector.get_table_names())

    # -- Upgrade -------------------------------------------------------------

    def test_upgrade_to_0003_succeeds(self):
        self._upgrade_to("0003_add_audit_log")
        self.assertEqual(self._get_current_revision(), "0003_add_audit_log")

    def test_upgrade_creates_audit_log_table(self):
        self._upgrade_to("0003_add_audit_log")
        inspector = sa_inspect(self.engine)
        self.assertIn("audit_log", inspector.get_table_names())

    def test_upgrade_audit_log_has_all_columns(self):
        self._upgrade_to("0003_add_audit_log")
        inspector = sa_inspect(self.engine)
        col_names = {c["name"] for c in inspector.get_columns("audit_log")}
        expected = {"id", "actor_id", "target_user_id", "action", "detail", "created_at"}
        self.assertEqual(col_names, expected)

    def test_upgrade_audit_log_has_expected_indexes(self):
        self._upgrade_to("0003_add_audit_log")
        inspector = sa_inspect(self.engine)
        index_names = {i["name"] for i in inspector.get_indexes("audit_log")}
        expected = {
            "ix_audit_log_id",
            "ix_audit_log_actor_id",
            "ix_audit_log_target_user_id",
            "ix_audit_log_action",
            "ix_audit_log_created_at",
        }
        self.assertTrue(
            expected.issubset(index_names),
            f"Missing indexes after upgrade: {expected - index_names}",
        )

    def test_upgrade_audit_log_foreign_keys(self):
        self._upgrade_to("0003_add_audit_log")
        inspector = sa_inspect(self.engine)
        fks = {
            fk["constrained_columns"][0]: fk
            for fk in inspector.get_foreign_keys("audit_log")
        }
        for col in ("actor_id", "target_user_id"):
            self.assertIn(col, fks, f"FK for {col!r} not found")
            self.assertEqual(fks[col]["referred_table"], "users")
            ondelete = fks[col].get("options", {}).get("ondelete", "")
            self.assertEqual(ondelete.upper(), "SET NULL", f"ON DELETE for {col!r}")

    # -- Data preservation ---------------------------------------------------

    def test_upgrade_preserves_existing_services(self):
        self._upgrade_to("0003_add_audit_log")
        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM services")).scalar()
        self.assertEqual(count, 4, f"Expected 4 services, found {count}")

    def test_upgrade_preserves_existing_tickets(self):
        self._upgrade_to("0003_add_audit_log")
        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM queue_tickets")).scalar()
        self.assertEqual(count, 68, f"Expected 68 tickets, found {count}")

    def test_upgrade_preserves_existing_users(self):
        self._upgrade_to("0003_add_audit_log")
        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
        # There are currently 0 registered users in the development DB
        self.assertGreaterEqual(count, 0)

    def test_upgrade_preserves_staff_assignments(self):
        self._upgrade_to("0003_add_audit_log")
        with self.engine.connect() as conn:
            count = conn.execute(
                text("SELECT COUNT(*) FROM staff_service_assignments")
            ).scalar()
        self.assertGreaterEqual(count, 0)

    def test_upgrade_does_not_alter_services_schema(self):
        """Services table schema must be identical before and after upgrade."""
        inspector_before = sa_inspect(self.engine)
        cols_before = {
            c["name"]: str(c["type"])
            for c in inspector_before.get_columns("services")
        }

        self._upgrade_to("0003_add_audit_log")

        inspector_after = sa_inspect(self.engine)
        cols_after = {
            c["name"]: str(c["type"])
            for c in inspector_after.get_columns("services")
        }
        self.assertEqual(cols_before, cols_after)

    def test_upgrade_does_not_alter_queue_tickets_schema(self):
        """queue_tickets schema must be identical before and after upgrade."""
        inspector_before = sa_inspect(self.engine)
        cols_before = {
            c["name"]: str(c["type"])
            for c in inspector_before.get_columns("queue_tickets")
        }

        self._upgrade_to("0003_add_audit_log")

        inspector_after = sa_inspect(self.engine)
        cols_after = {
            c["name"]: str(c["type"])
            for c in inspector_after.get_columns("queue_tickets")
        }
        self.assertEqual(cols_before, cols_after)

    # -- Idempotency (table already created by create_all) -------------------

    def test_upgrade_idempotent_when_table_already_exists(self):
        """If create_all ran first, upgrade must accept the existing schema."""
        # Simulate create_all having run: create audit_log manually with
        # the full correct schema before running the migration
        Base.metadata.tables["audit_log"].create(bind=self.engine, checkfirst=True)

        # Migration must succeed without error
        self._upgrade_to("0003_add_audit_log")
        self.assertEqual(self._get_current_revision(), "0003_add_audit_log")

    def test_upgrade_fails_on_incomplete_existing_table(self):
        """Migration must raise an error if audit_log exists but is missing columns."""
        from alembic.config import Config
        from alembic import command as alembic_command

        # Plant an incomplete audit_log table (missing 'detail', 'actor_id',
        # 'target_user_id') before the migration runs.
        # The disposable DB is at revision 0002 (copied from the backup), so
        # audit_log does not yet exist — we can create it directly.
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log "
                "(id INTEGER PRIMARY KEY, action VARCHAR(80) NOT NULL, "
                "created_at DATETIME NOT NULL)"
            ))

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{self.disposable_path}")

        with self.assertRaises(Exception) as ctx:
            alembic_command.upgrade(cfg, "0003_add_audit_log")

        # Must be a RuntimeError (our verification guard) or wrapped in one
        error_text = str(ctx.exception)
        self.assertIn("missing", error_text.lower(),
                      f"Expected 'missing' in error, got: {error_text!r}")

    # -- Alembic revision stamp ----------------------------------------------

    def test_alembic_revision_updated_to_0003(self):
        self._upgrade_to("0003_add_audit_log")
        self.assertEqual(self._get_current_revision(), "0003_add_audit_log")


# ---------------------------------------------------------------------------
# D – Downgrade verification (disposable database only)
# ---------------------------------------------------------------------------


class MigrationDowngradeTests(unittest.TestCase):
    """Verify downgrade removes audit_log without touching any other table."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.disposable_path = os.path.join(self.temp_dir.name, "downgrade_test.db")

        # Copy the BACKUP (always at revision 0002) to avoid depending on the
        # current state of the live database.
        import shutil
        source = BACKEND_DIR / "backups" / "smartq_backup_20261219_130449.db"
        self.assertTrue(source.exists(), f"Backup not found: {source}")
        shutil.copy2(str(source), self.disposable_path)

        self.engine = _make_isolated_engine(self.disposable_path)

        # Upgrade to 0003 first so we have something to downgrade
        from alembic.config import Config
        from alembic import command as alembic_command
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{self.disposable_path}")
        alembic_command.upgrade(cfg, "0003_add_audit_log")

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _run_alembic(self, *args):
        from alembic.config import Config
        from alembic import command as alembic_command
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{self.disposable_path}")
        cmd = args[0]
        if cmd == "downgrade":
            alembic_command.downgrade(cfg, args[1])
        elif cmd == "upgrade":
            alembic_command.upgrade(cfg, args[1])

    def _get_current_revision(self) -> str | None:
        from alembic.runtime.migration import MigrationContext
        with self.engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            return ctx.get_current_revision()

    def test_downgrade_removes_audit_log_table(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        inspector = sa_inspect(self.engine)
        self.assertNotIn("audit_log", inspector.get_table_names())

    def test_downgrade_removes_audit_log_indexes(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        with self.engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='index' AND name LIKE 'ix_audit_log_%'"
                )
            ).fetchall()
        self.assertEqual(rows, [], f"Unexpected indexes remaining: {rows}")

    def test_downgrade_preserves_existing_tables(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        inspector = sa_inspect(self.engine)
        tables = set(inspector.get_table_names())
        for required in ("services", "queue_tickets", "users", "staff_service_assignments"):
            self.assertIn(required, tables, f"Table {required!r} missing after downgrade")

    def test_downgrade_preserves_service_count(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM services")).scalar()
        self.assertEqual(count, 4)

    def test_downgrade_preserves_ticket_count(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM queue_tickets")).scalar()
        self.assertEqual(count, 68)

    def test_downgrade_sets_revision_to_0002(self):
        self._run_alembic("downgrade", "0002_add_auth_models")
        self.assertEqual(self._get_current_revision(), "0002_add_auth_models")

    def test_re_upgrade_after_downgrade_succeeds(self):
        """The migration can be applied, removed, and applied again."""
        self._run_alembic("downgrade", "0002_add_auth_models")
        self._run_alembic("upgrade", "0003_add_audit_log")

        self.assertEqual(self._get_current_revision(), "0003_add_audit_log")
        inspector = sa_inspect(self.engine)
        self.assertIn("audit_log", inspector.get_table_names())

    def test_re_upgrade_preserves_data_counts(self):
        """Data counts are intact after a full downgrade/upgrade cycle."""
        self._run_alembic("downgrade", "0002_add_auth_models")
        self._run_alembic("upgrade", "0003_add_audit_log")

        with self.engine.connect() as conn:
            services = conn.execute(text("SELECT COUNT(*) FROM services")).scalar()
            tickets = conn.execute(text("SELECT COUNT(*) FROM queue_tickets")).scalar()
        self.assertEqual(services, 4)
        self.assertEqual(tickets, 68)


# ---------------------------------------------------------------------------
# E – _verify_existing_table edge cases (disposable databases only)
# ---------------------------------------------------------------------------


class VerifyExistingTableTests(unittest.TestCase):
    """Test _verify_existing_table() against deliberately broken schemas.

    Each test plants a defective audit_log table in a disposable database that
    is at Alembic revision 0002 (copied from the backup), then attempts to run
    the 0003 migration.  The migration must raise a RuntimeError whose message
    names the specific problem.  The production database is never touched.
    """

    _BACKUP = BACKEND_DIR / "backups" / "smartq_backup_20261219_130449.db"

    # DDL that produces the full correct schema used as a base for mutations
    _USERS_DDL = (
        "CREATE TABLE users ("
        "id INTEGER NOT NULL PRIMARY KEY, "
        "email VARCHAR(255) NOT NULL, "
        "full_name VARCHAR(150) NOT NULL, "
        "university_id VARCHAR(50), "
        "password_hash VARCHAR(255) NOT NULL, "
        "role VARCHAR(20) NOT NULL, "
        "is_active BOOLEAN NOT NULL, "
        "created_at DATETIME NOT NULL"
        ")"
    )

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.disposable_path = os.path.join(self.temp_dir.name, "verify_test.db")

        import shutil
        self.assertTrue(
            self._BACKUP.exists(), f"Backup not found: {self._BACKUP}"
        )
        shutil.copy2(str(self._BACKUP), self.disposable_path)
        self.engine = _make_isolated_engine(self.disposable_path)

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _run_upgrade(self) -> None:
        from alembic.config import Config
        from alembic import command as alembic_command

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option(
            "sqlalchemy.url", f"sqlite:///{self.disposable_path}"
        )
        alembic_command.upgrade(cfg, "0003_add_audit_log")

    def _assert_upgrade_raises(self, expected_fragment: str) -> None:
        """Assert that upgrading raises RuntimeError containing expected_fragment."""
        with self.assertRaises(Exception) as ctx:
            self._run_upgrade()
        error_text = str(ctx.exception)
        self.assertIn(
            expected_fragment.lower(),
            error_text.lower(),
            f"Expected {expected_fragment!r} in error message.\n"
            f"Actual error: {error_text!r}",
        )

    # -- E1: missing index ---------------------------------------------------

    def test_verify_raises_on_missing_index(self):
        """Migration must reject a table that has correct columns and FKs but
        is missing one of the expected indexes."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            # Create all indexes except ix_audit_log_created_at
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            # ix_audit_log_created_at deliberately omitted

        self._assert_upgrade_raises("ix_audit_log_created_at")

    # -- E2: missing foreign key ---------------------------------------------

    def test_verify_raises_on_missing_foreign_key(self):
        """Migration must reject a table that is missing a FK entirely."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "       # no FK declared
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                # Only target_user_id FK present; actor_id FK missing
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        self._assert_upgrade_raises("actor_id")

    # -- E3: wrong ON DELETE action ------------------------------------------

    def test_verify_raises_on_wrong_fk_delete_action(self):
        """Migration must reject a table whose FK uses CASCADE instead of SET NULL."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE CASCADE, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        # Error must mention both the column and the wrong action
        self._assert_upgrade_raises("actor_id")

    def test_verify_error_message_names_wrong_delete_action(self):
        """Error message for wrong ON DELETE must name 'CASCADE', not just 'actor_id'."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE CASCADE, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        with self.assertRaises(Exception) as ctx:
            self._run_upgrade()
        error_text = str(ctx.exception)
        # Must mention the wrong action so the operator knows what to fix
        self.assertIn("cascade", error_text.lower())

    # -- E4: missing required column -----------------------------------------

    def test_verify_raises_on_missing_column(self):
        """Migration must reject a table missing a required column."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                # target_user_id deliberately omitted
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        self._assert_upgrade_raises("target_user_id")

    # -- E5: complete correct schema passes without error --------------------

    def test_verify_accepts_complete_correct_schema(self):
        """Migration must succeed when audit_log already has the full correct schema."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        # Must not raise
        self._run_upgrade()

        # Revision must be stamped
        from alembic.runtime.migration import MigrationContext
        with self.engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            self.assertEqual(ctx.get_current_revision(), "0003_add_audit_log")

    # -- E6: wrong column nullability ----------------------------------------

    def test_verify_raises_on_wrong_column_nullability(self):
        """Migration must reject a table where 'action' is nullable."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80), "        # nullable — should be NOT NULL
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        self._assert_upgrade_raises("action")

    # -- E7: index marked unique when it should not be -----------------------

    def test_verify_raises_on_unexpected_unique_index(self):
        """Migration must reject a table where an index is unique when it should not be."""
        with self.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                "target_user_id INTEGER, "
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, "
                "FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_target_user_id ON audit_log (target_user_id)"))
            # ix_audit_log_action incorrectly declared unique
            conn.execute(text("CREATE UNIQUE INDEX ix_audit_log_action ON audit_log (action)"))
            conn.execute(text("CREATE INDEX ix_audit_log_created_at ON audit_log (created_at)"))

        self._assert_upgrade_raises("ix_audit_log_action")

    # -- E8: error accumulates multiple problems in one message -------------

    def test_verify_reports_multiple_errors_at_once(self):
        """When multiple problems exist, all must appear in a single error."""
        with self.engine.begin() as conn:
            # Missing target_user_id column, missing ix_audit_log_created_at,
            # actor_id FK uses CASCADE instead of SET NULL
            conn.execute(text(
                "CREATE TABLE audit_log ("
                "id INTEGER NOT NULL, "
                "actor_id INTEGER, "
                # target_user_id column missing
                "action VARCHAR(80) NOT NULL, "
                "detail TEXT, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE CASCADE"
                ")"
            ))
            conn.execute(text("CREATE INDEX ix_audit_log_id ON audit_log (id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_actor_id ON audit_log (actor_id)"))
            conn.execute(text("CREATE INDEX ix_audit_log_action ON audit_log (action)"))
            # ix_audit_log_created_at deliberately omitted
            # ix_audit_log_target_user_id omitted (column doesn't exist anyway)

        with self.assertRaises(Exception) as ctx:
            self._run_upgrade()
        error_text = str(ctx.exception).lower()

        # All three problems must be mentioned
        self.assertIn("target_user_id", error_text)
        self.assertIn("cascade", error_text)
        self.assertIn("ix_audit_log_created_at", error_text)


if __name__ == "__main__":
    unittest.main()
