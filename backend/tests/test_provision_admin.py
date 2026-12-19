import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base  # noqa: E402
from app.models import AuditLog, User, UserRole  # noqa: E402
from app.security import verify_password  # noqa: E402
from scripts.provision_admin import (  # noqa: E402
    _interactive_provision,
    provision_admin,
)


class ProvisionAdminTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_provision.db")
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
        )
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
        )
        Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _count_users(self, db):
        return db.scalar(select(func.count()).select_from(User))

    def _count_admin_users(self, db):
        return db.scalar(
            select(func.count()).select_from(User).where(
                User.role == UserRole.ADMIN.value
            )
        )

    def _count_audit_logs(self, db):
        return db.scalar(select(func.count()).select_from(AuditLog))

    # --- successful provisioning ---
    def test_successful_provisioning(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="System Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 0)

            user = db.scalar(
                select(User).where(User.role == UserRole.ADMIN.value)
            )
            self.assertIsNotNone(user)
            self.assertEqual(user.email, "admin@example.edu")
            self.assertEqual(user.full_name, "System Admin")
            self.assertEqual(user.role, UserRole.ADMIN.value)
            self.assertTrue(user.is_active)

            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.provisioned"
                )
            )
            self.assertIsNotNone(audit)
            self.assertIsNone(audit.actor_id)
            self.assertEqual(audit.target_user_id, user.id)
            data = json.loads(audit.detail)
            self.assertEqual(data["email"], "admin@example.edu")
        finally:
            db.close()

    def test_provisioning_creates_exactly_one_admin(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="System Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 0)
            self.assertEqual(self._count_admin_users(db), 1)
            self.assertEqual(self._count_audit_logs(db), 1)
        finally:
            db.close()

    # --- duplicate prevention ---
    def test_refuse_if_admin_already_exists_active(self):
        db = self.SessionLocal()
        try:
            existing = User(
                email="existing.admin@example.edu",
                full_name="Existing Admin",
                password_hash="$argon2id$v=19$test$hash",
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(existing)
            db.commit()

            result = provision_admin(
                db,
                email="new.admin@example.edu",
                full_name="New Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_admin_users(db), 1)
        finally:
            db.close()

    def test_refuse_if_admin_already_exists_inactive(self):
        db = self.SessionLocal()
        try:
            existing = User(
                email="inactive.admin@example.edu",
                full_name="Inactive Admin",
                password_hash="$argon2id$v=19$test$hash",
                role=UserRole.ADMIN.value,
                is_active=False,
            )
            db.add(existing)
            db.commit()

            result = provision_admin(
                db,
                email="new.admin@example.edu",
                full_name="New Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_admin_users(db), 1)
        finally:
            db.close()

    def test_refuse_if_email_already_taken(self):
        db = self.SessionLocal()
        try:
            existing = User(
                email="admin@example.edu",
                full_name="Existing User",
                password_hash="$argon2id$v=19$test$hash",
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            db.add(existing)
            db.commit()

            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="New Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 1)
        finally:
            db.close()

    # --- invalid input ---
    def test_empty_email_rejected(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db, email="", full_name="Name", password="StrongPassword123!"
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 0)
            self.assertEqual(self._count_audit_logs(db), 0)
        finally:
            db.close()

    def test_whitespace_email_rejected(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db, email="   ", full_name="Name", password="StrongPassword123!"
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 0)
        finally:
            db.close()

    def test_empty_full_name_rejected(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 0)
        finally:
            db.close()

    def test_whitespace_full_name_rejected(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="   ",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 0)
        finally:
            db.close()

    def test_empty_password_rejected(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="Name",
                password="",
            )
            self.assertEqual(result, 1)
            self.assertEqual(self._count_users(db), 0)
        finally:
            db.close()

    # --- password hashing ---
    def test_password_is_argon2_hashed(self):
        db = self.SessionLocal()
        try:
            result = provision_admin(
                db,
                email="admin@example.edu",
                full_name="System Admin",
                password="StrongPassword123!",
            )
            self.assertEqual(result, 0)

            user = db.scalar(
                select(User).where(User.email == "admin@example.edu")
            )
            self.assertIsNotNone(user)
            self.assertTrue(user.password_hash.startswith("$argon2"))
            self.assertNotEqual(user.password_hash, "StrongPassword123!")
            self.assertTrue(
                verify_password("StrongPassword123!", user.password_hash)
            )
            self.assertFalse(
                verify_password("WrongPassword!", user.password_hash)
            )
        finally:
            db.close()

    # --- transaction rollback ---
    def test_rollback_on_commit_failure(self):
        db = self.SessionLocal()
        try:
            with patch.object(
                db, "commit", side_effect=Exception("commit failed")
            ):
                with self.assertRaises(Exception):
                    provision_admin(
                        db,
                        email="admin@example.edu",
                        full_name="System Admin",
                        password="StrongPassword123!",
                    )
        finally:
            db.close()

        fresh = self.SessionLocal()
        try:
            self.assertEqual(self._count_users(fresh), 0)
            self.assertEqual(self._count_audit_logs(fresh), 0)
        finally:
            fresh.close()

    # --- interactive provisioning ---
    def test_interactive_provisioning_success(self):
        db = self.SessionLocal()
        try:
            with patch(
                "builtins.input", side_effect=["admin@example.edu", "System Admin"]
            ):
                with patch("getpass.getpass", return_value="StrongPassword123!"):
                    code = _interactive_provision(db)
            self.assertEqual(code, 0)

            user = db.scalar(
                select(User).where(User.role == UserRole.ADMIN.value)
            )
            self.assertIsNotNone(user)
            self.assertEqual(user.email, "admin@example.edu")

            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.provisioned"
                )
            )
            self.assertIsNotNone(audit)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
