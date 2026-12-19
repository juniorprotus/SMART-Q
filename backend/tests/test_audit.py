import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base  # noqa: E402
from app.models import AuditLog, User  # noqa: E402
from app.services.audit import (  # noqa: E402
    AUDIT_ACTION_USER_CREATE,
    AUDIT_ACTION_USER_DELETE,
    AUDIT_ACTION_USER_ROLE_CHANGE,
    AUDIT_ACTION_USER_UPDATE,
    AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE,
    log_action,
)


class AuditServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_audit.db")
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

        self.db = self.SessionLocal()
        self.actor = User(
            email="admin@example.edu",
            full_name="Admin User",
            password_hash="$argon2id$v=19$test$hash",
            role="admin",
            is_active=True,
        )
        self.target = User(
            email="staff@example.edu",
            full_name="Staff User",
            password_hash="$argon2id$v=19$test$hash",
            role="staff",
            is_active=True,
        )
        self.db.add_all([self.actor, self.target])
        self.db.commit()
        self.db.refresh(self.actor)
        self.db.refresh(self.target)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _fresh_session(self):
        return self.SessionLocal()

    # --- audit record creation ---
    def test_log_action_creates_record(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"email": "new@example.edu"},
        )
        self.assertIsInstance(audit, AuditLog)
        self.assertEqual(audit.action, AUDIT_ACTION_USER_CREATE)
        self.assertEqual(audit.actor_id, self.actor.id)
        self.assertEqual(audit.target_user_id, self.target.id)
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNotNone(row)
            self.assertEqual(row.action, AUDIT_ACTION_USER_CREATE)
            self.assertEqual(row.actor_id, self.actor.id)
            self.assertEqual(row.target_user_id, self.target.id)

    # --- nullable actor and target ids ---
    def test_nullable_actor_and_target(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_DELETE,
            actor_id=None,
            target_user_id=None,
            detail=None,
        )
        self.assertIsNone(audit.actor_id)
        self.assertIsNone(audit.target_user_id)
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNotNone(row)
            self.assertIsNone(row.actor_id)
            self.assertIsNone(row.target_user_id)

    def test_actor_only(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_DELETE,
            actor_id=self.actor.id,
            target_user_id=None,
            detail={"reason": "spam"},
        )
        self.assertEqual(audit.actor_id, self.actor.id)
        self.assertIsNone(audit.target_user_id)
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertEqual(row.actor_id, self.actor.id)
            self.assertIsNone(row.target_user_id)

    def test_target_only(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_DELETE,
            actor_id=None,
            target_user_id=self.target.id,
            detail={"reason": "spam"},
        )
        self.assertIsNone(audit.actor_id)
        self.assertEqual(audit.target_user_id, self.target.id)
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNone(row.actor_id)
            self.assertEqual(row.target_user_id, self.target.id)

    # --- JSON metadata serialization ---
    def test_metadata_serialized_to_json(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_ROLE_CHANGE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"from": "student", "to": "staff", "count": 3},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNotNone(row)
            data = json.loads(row.detail)
            self.assertEqual(data["from"], "student")
            self.assertEqual(data["to"], "staff")
            self.assertEqual(data["count"], 3)

    def test_metadata_roundtrips_non_string_types(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
            detail={"active": True, "ratio": 0.5, "tags": ["a", "b"]},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertTrue(data["active"])
            self.assertEqual(data["ratio"], 0.5)
            self.assertEqual(data["tags"], ["a", "b"])

    # --- empty or omitted metadata ---
    def test_omitted_metadata_stores_null(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
        )
        self.assertIsNone(audit.detail)
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNone(row.detail)

    def test_empty_metadata_stores_null(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
            detail={},
        )
        self.assertIsNone(audit.detail)

    def test_metadata_with_only_sensitive_keys_stores_null(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"password": "secret"},
        )
        self.assertIsNone(audit.detail)

    # --- invalid action names ---
    def test_empty_action_rejected(self):
        with self.assertRaises(ValueError):
            log_action(self.db, "")

    def test_whitespace_action_rejected(self):
        with self.assertRaises(ValueError):
            log_action(self.db, "   ")

    def test_non_string_action_rejected(self):
        with self.assertRaises(ValueError):
            log_action(self.db, 123)

    def test_none_action_rejected(self):
        with self.assertRaises(ValueError):
            log_action(self.db, None)

    def test_action_too_long_rejected(self):
        with self.assertRaises(ValueError):
            log_action(self.db, "x" * 81)

    def test_action_exactly_80_chars_accepted(self):
        audit = log_action(
            self.db,
            "a" * 80,
            actor_id=self.actor.id,
        )
        self.assertEqual(audit.action, "a" * 80)
        self.db.rollback()

    # --- sensitive information handling ---
    def test_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={
                "full_name": "Changed Name",
                "password": "secret123",
                "password_hash": "$argon2id$...",
                "access_token": "eyJ...",
                "jwt": "token",
                "secret_key": "sk-live",
                "authorization": "Bearer x",
            },
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["full_name"], "Changed Name")
            self.assertNotIn("password", data)
            self.assertNotIn("password_hash", data)
            self.assertNotIn("access_token", data)
            self.assertNotIn("jwt", data)
            self.assertNotIn("secret_key", data)
            self.assertNotIn("authorization", data)

    def test_nested_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"profile": {"password": "pw", "name": "X"}},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["profile"]["name"], "X")
            self.assertNotIn("password", data["profile"])

    def test_case_insensitive_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"PASSWORD": "pw", "Access_Token": "tok", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("PASSWORD", data)
            self.assertNotIn("Access_Token", data)

    # --- additional sensitive-key variations ---
    def test_camelcase_password_hash_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"passwordHash": "secret", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("passwordHash", data)

    def test_client_secret_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"client_secret": "sk-live", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("client_secret", data)

    def test_camelcase_api_key_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"apiKey": "sk-live", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("apiKey", data)

    def test_private_key_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"private_key": "-----BEGIN KEY-----", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("private_key", data)

    def test_credentials_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"credentials": "base64blob", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("credentials", data)

    def test_authorization_header_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"authorization_header": "Bearer eyJ", "name": "X"},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["name"], "X")
            self.assertNotIn("authorization_header", data)

    def test_mixed_case_separator_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={
                "PASSWORD_HASH": "$argon2...",
                "Access-Token": "tok",
                "PrivateKey": "key",
                "CREDENTIALS": "blob",
                "AuthorizationHeader": "Bearer x",
                "safe_field": "kept",
            },
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["safe_field"], "kept")
            self.assertNotIn("PASSWORD_HASH", data)
            self.assertNotIn("Access-Token", data)
            self.assertNotIn("PrivateKey", data)
            self.assertNotIn("CREDENTIALS", data)
            self.assertNotIn("AuthorizationHeader", data)

    def test_nested_dict_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={
                "profile": {
                    "passwordHash": "pw",
                    "display_name": "Alice",
                },
                "meta": {
                    "client_secret": "secret",
                    "note": "info",
                },
            },
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["profile"]["display_name"], "Alice")
            self.assertNotIn("passwordHash", data["profile"])
            self.assertEqual(data["meta"]["note"], "info")
            self.assertNotIn("client_secret", data["meta"])

    def test_list_of_dicts_sensitive_keys_scrubbed(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_UPDATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={
                "tokens": [
                    {"accessToken": "tok1", "label": "one"},
                    {"access_token": "tok2", "label": "two"},
                ],
            },
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            data = json.loads(row.detail)
            self.assertEqual(data["tokens"][0]["label"], "one")
            self.assertNotIn("accessToken", data["tokens"][0])
            self.assertEqual(data["tokens"][1]["label"], "two")
            self.assertNotIn("access_token", data["tokens"][1])

    # --- audit record persistence after caller commits ---
    def test_record_persists_after_commit(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE,
            actor_id=self.actor.id,
            target_user_id=self.target.id,
            detail={"service_id": 1},
        )
        self.db.commit()

        with self._fresh_session() as fresh:
            row = fresh.scalar(
                select(AuditLog).where(AuditLog.id == audit.id)
            )
            self.assertIsNotNone(row)
            self.assertEqual(row.action, AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE)

    # --- audit record absence after caller rolls back ---
    def test_record_absent_after_rollback(self):
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
            detail={"email": "x@example.edu"},
        )
        self.db.rollback()

        with self._fresh_session() as fresh:
            count = fresh.scalar(
                select(func.count()).select_from(AuditLog).where(
                    AuditLog.action == AUDIT_ACTION_USER_CREATE
                )
            )
            self.assertEqual(count, 0)

    # --- helper does not independently commit ---
    def test_helper_does_not_independently_commit(self):
        # Stage but do not commit.
        audit = log_action(
            self.db,
            AUDIT_ACTION_USER_CREATE,
            actor_id=self.actor.id,
            detail={"email": "x@example.edu"},
        )

        # A separate session must not see the uncommitted record.
        with self._fresh_session() as fresh:
            count = fresh.scalar(
                select(func.count()).select_from(AuditLog).where(
                    AuditLog.action == AUDIT_ACTION_USER_CREATE
                )
            )
            self.assertEqual(count, 0)

        # After the caller commits, the record becomes visible.
        self.db.commit()
        with self._fresh_session() as fresh:
            count = fresh.scalar(
                select(func.count()).select_from(AuditLog).where(
                    AuditLog.action == AUDIT_ACTION_USER_CREATE
                )
            )
            self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
