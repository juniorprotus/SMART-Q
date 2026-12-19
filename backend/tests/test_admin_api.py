import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

import anyio
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app, ensure_queue_indexes  # noqa: E402
from app.models import (  # noqa: E402
    AuditLog,
    Service,
    User,
    UserRole,
)
from app.security import (  # noqa: E402
    create_access_token,
    hash_password,
    verify_password,
)


class AuthASGITestClient:
    """In-process ASGI test client supporting custom request headers."""

    def __init__(self, asgi_app):
        self.app = asgi_app

    def request(
        self,
        method: str,
        path: str,
        json_body: dict | None = None,
        params: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict | list | str]:
        query_string = urlencode(params or {}, doseq=True).encode("utf-8")
        body_bytes = (
            json.dumps(json_body).encode("utf-8")
            if json_body is not None
            else b""
        )
        asgi_headers = [(b"host", b"testserver")]
        if json_body is not None:
            asgi_headers.append((b"content-type", b"application/json"))
            asgi_headers.append(
                (b"content-length", str(len(body_bytes)).encode("utf-8"))
            )
        for key, value in (headers or {}).items():
            asgi_headers.append(
                (key.lower().encode("utf-8"), value.encode("utf-8"))
            )

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("utf-8"),
            "query_string": query_string,
            "headers": asgi_headers,
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }

        async def _call():
            sent = False
            status_code = 500
            chunks: list[bytes] = []

            async def receive():
                nonlocal sent
                if not sent:
                    sent = True
                    return {
                        "type": "http.request",
                        "body": body_bytes,
                        "more_body": False,
                    }
                return {"type": "http.disconnect"}

            async def send(message):
                nonlocal status_code
                if message["type"] == "http.response.start":
                    status_code = message["status"]
                elif message["type"] == "http.response.body":
                    chunks.append(message.get("body", b""))

            await self.app(scope, receive, send)
            raw = b"".join(chunks).decode("utf-8")
            try:
                parsed = json.loads(raw) if raw else ""
            except json.JSONDecodeError:
                parsed = raw
            return status_code, parsed

        return anyio.run(_call)

    def get(self, path, params=None, headers=None):
        return self.request("GET", path, params=params, headers=headers)

    def post(self, path, json_body=None, headers=None):
        return self.request("POST", path, json_body=json_body, headers=headers)

    def patch(self, path, json_body=None, headers=None):
        return self.request("PATCH", path, json_body=json_body, headers=headers)


class AdminAPITests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-jwt-signing-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_admin_api.db")
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
        )
        self.TestingSessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
        )
        Base.metadata.create_all(bind=self.engine)
        ensure_queue_indexes(self.engine)

        # Seed an admin user for authentication.
        with self.TestingSessionLocal() as db:
            admin = User(
                email="admin@example.edu",
                full_name="System Admin",
                password_hash=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            staff = User(
                email="staff@example.edu",
                full_name="Queue Staff",
                password_hash=hash_password("StaffPassword123!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            student = User(
                email="student@example.edu",
                full_name="Regular Student",
                password_hash=hash_password("StudentPassword123!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            db.add_all([admin, staff, student])
            db.commit()
            db.refresh(admin)
            db.refresh(staff)
            db.refresh(student)
            self.admin_id = admin.id
            self.staff_id = staff.id
            self.student_id = student.id

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = AuthASGITestClient(app)

        # Create JWT tokens for each role.
        self.admin_token = create_access_token(
            user_id=self.admin_id, role=UserRole.ADMIN.value
        )
        self.staff_token = create_access_token(
            user_id=self.staff_id, role=UserRole.STAFF.value
        )
        self.student_token = create_access_token(
            user_id=self.student_id, role=UserRole.STUDENT.value
        )

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()
        if self._prev_secret is None:
            os.environ.pop("SECRET_KEY", None)
        else:
            os.environ["SECRET_KEY"] = self._prev_secret
        get_settings.cache_clear()

    def _admin_headers(self):
        return {"Authorization": f"Bearer {self.admin_token}"}

    def _staff_headers(self):
        return {"Authorization": f"Bearer {self.staff_token}"}

    def _student_headers(self):
        return {"Authorization": f"Bearer {self.student_token}"}

    def _count_active_admins(self, db):
        return db.scalar(
            select(func.count()).select_from(User).where(
                User.role == UserRole.ADMIN.value,
                User.is_active.is_(True),
            )
        )

    def _count_audit_logs(self, db, action=None):
        stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        return db.scalar(stmt)

    # --- Authentication / authorization ---

    def test_unauthenticated_requests_rejected(self):
        code, _ = self.client.get("/api/admin/users")
        self.assertEqual(code, 401)

        code, _ = self.client.get(f"/api/admin/users/{self.admin_id}")
        self.assertEqual(code, 401)

        code, _ = self.client.post(
            "/api/admin/users",
            {"email": "x@example.edu", "full_name": "X", "password": "StrongPassword123!"},
        )
        self.assertEqual(code, 401)

    def test_student_cannot_access_admin_endpoints(self):
        code, _ = self.client.get(
            "/api/admin/users", headers=self._student_headers()
        )
        self.assertEqual(code, 403)

        code, _ = self.client.post(
            "/api/admin/users",
            {"email": "x@example.edu", "full_name": "X", "password": "StrongPassword123!"},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 403)

    def test_staff_cannot_access_admin_endpoints(self):
        code, _ = self.client.get(
            "/api/admin/users", headers=self._staff_headers()
        )
        self.assertEqual(code, 403)

    # --- List users ---

    def test_admin_can_list_users(self):
        code, users = self.client.get(
            "/api/admin/users", headers=self._admin_headers()
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(users), 3)
        roles = {u["role"] for u in users}
        self.assertEqual(roles, {UserRole.ADMIN.value, UserRole.STAFF.value, UserRole.STUDENT.value})
        # No password hashes exposed.
        for u in users:
            self.assertNotIn("password_hash", u)
            self.assertNotIn("password", u)

    def test_list_users_search_by_email(self):
        code, users = self.client.get(
            "/api/admin/users",
            params={"search": "admin@example.edu"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["email"], "admin@example.edu")

    def test_list_users_search_by_full_name(self):
        code, users = self.client.get(
            "/api/admin/users",
            params={"search": "Queue Staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["full_name"], "Queue Staff")

    def test_list_users_role_filter(self):
        code, users = self.client.get(
            "/api/admin/users",
            params={"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["role"], UserRole.STAFF.value)

    def test_list_users_active_filter(self):
        code, users = self.client.get(
            "/api/admin/users",
            params={"is_active": "true"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(users), 3)

    # --- Get user details ---

    def test_admin_can_get_user_details(self):
        code, user = self.client.get(
            f"/api/admin/users/{self.admin_id}", headers=self._admin_headers()
        )
        self.assertEqual(code, 200)
        self.assertEqual(user["id"], self.admin_id)
        self.assertEqual(user["email"], "admin@example.edu")
        self.assertEqual(user["role"], UserRole.ADMIN.value)
        self.assertNotIn("password_hash", user)

    def test_get_user_nonexistent_returns_404(self):
        code, body = self.client.get(
            "/api/admin/users/99999", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)
        self.assertIn("not found", body["detail"].lower())

    # --- Create staff account ---

    def test_admin_can_create_staff_account(self):
        code, created = self.client.post(
            "/api/admin/users",
            {
                "email": "newstaff@example.edu",
                "full_name": "New Staff Member",
                "password": "StrongPassword123!",
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201)
        self.assertEqual(created["email"], "newstaff@example.edu")
        self.assertEqual(created["full_name"], "New Staff Member")
        self.assertEqual(created["role"], UserRole.STAFF.value)
        self.assertNotIn("password_hash", created)

        # Verify password is hashed in the database.
        with self.TestingSessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == "newstaff@example.edu")
            )
            self.assertIsNotNone(user)
            self.assertTrue(user.password_hash.startswith("$argon2"))
            self.assertTrue(
                verify_password("StrongPassword123!", user.password_hash)
            )

        # Verify audit record created.
        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.created",
                    AuditLog.target_user_id == user.id,
                )
            )
            self.assertIsNotNone(audit)
            self.assertEqual(audit.actor_id, self.admin_id)
            data = json.loads(audit.detail)
            self.assertEqual(data["email"], "newstaff@example.edu")
            self.assertEqual(data["role"], "staff")

    def test_create_staff_client_cannot_specify_admin_role(self):
        # ConfigDict(extra="forbid") rejects unexpected fields such as "role".
        code, body = self.client.post(
            "/api/admin/users",
            {
                "email": "noadmin@example.edu",
                "full_name": "No Admin",
                "password": "StrongPassword123!",
                "role": "admin",
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 422)
        self.assertIn("role", body["detail"][0]["loc"])

    def test_create_staff_duplicate_email_rejected(self):
        code1, _ = self.client.post(
            "/api/admin/users",
            {
                "email": "dup@example.edu",
                "full_name": "First Staff",
                "password": "StrongPassword123!",
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code1, 201)

        code2, body2 = self.client.post(
            "/api/admin/users",
            {
                "email": "DUP@EXAMPLE.EDU",
                "full_name": "Second Staff",
                "password": "AnotherPassword123!",
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code2, 409)
        self.assertIn("email", body2["detail"].lower())

    def test_create_staff_invalid_input_rejected(self):
        # Empty email
        code, _ = self.client.post(
            "/api/admin/users",
            {"email": "", "full_name": "Name", "password": "StrongPassword123!"},
            headers=self._admin_headers(),
        )
        self.assertIn(code, (400, 422))

        # Empty full name
        code, _ = self.client.post(
            "/api/admin/users",
            {"email": "x@example.edu", "full_name": "", "password": "StrongPassword123!"},
            headers=self._admin_headers(),
        )
        self.assertIn(code, (400, 422))

        # Short password
        code, _ = self.client.post(
            "/api/admin/users",
            {"email": "x@example.edu", "full_name": "Name", "password": "short"},
            headers=self._admin_headers(),
        )
        self.assertIn(code, (400, 422))

    # --- Activate ---

    def test_admin_can_activate_user(self):
        with self.TestingSessionLocal() as db:
            user = User(
                email="inactive@example.edu",
                full_name="Inactive User",
                password_hash=hash_password("Password123!"),
                role=UserRole.STAFF.value,
                is_active=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            target_id = user.id

        code, updated = self.client.patch(
            f"/api/admin/users/{target_id}/activate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["id"], target_id)

        with self.TestingSessionLocal() as db:
            user = db.get(User, target_id)
            self.assertTrue(user.is_active)

            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.activated",
                    AuditLog.target_user_id == target_id,
                )
            )
            self.assertIsNotNone(audit)
            self.assertEqual(audit.actor_id, self.admin_id)

    def test_activate_already_active_no_audit_entry(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.activated")

        code, _ = self.client.patch(
            f"/api/admin/users/{self.admin_id}/activate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.activated")
            self.assertEqual(after, before)  # No new audit entry

    def test_activate_nonexistent_returns_404(self):
        code, body = self.client.patch(
            "/api/admin/users/99999/activate", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)

    # --- Deactivate ---

    def test_admin_can_deactivate_user(self):
        with self.TestingSessionLocal() as db:
            user = User(
                email="todeactivate@example.edu",
                full_name="To Deactivate",
                password_hash=hash_password("Password123!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            target_id = user.id

        code, updated = self.client.patch(
            f"/api/admin/users/{target_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["id"], target_id)

        with self.TestingSessionLocal() as db:
            user = db.get(User, target_id)
            self.assertFalse(user.is_active)

            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.deactivated",
                    AuditLog.target_user_id == target_id,
                )
            )
            self.assertIsNotNone(audit)

    def test_self_deactivation_rejected(self):
        code, body = self.client.patch(
            f"/api/admin/users/{self.admin_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)
        self.assertIn("own account", body["detail"].lower())

        with self.TestingSessionLocal() as db:
            self.assertTrue(self._count_active_admins(db) >= 1)

    def test_last_active_admin_cannot_be_deactivated(self):
        """Self-deactivation of the only remaining admin is rejected."""
        # Create a second admin, then deactivate it, leaving only self.admin_id.
        with self.TestingSessionLocal() as db:
            admin2 = User(
                email="admin2@example.edu",
                full_name="Admin Two",
                password_hash=hash_password("Password123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(admin2)
            db.commit()
            db.refresh(admin2)
            admin2_id = admin2.id

        # Deactivate admin2 (using admin1's token).
        code, _ = self.client.patch(
            f"/api/admin/users/{admin2_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        # Now self.admin_id is the last active admin. Self-deactivation rejected.
        code, body = self.client.patch(
            f"/api/admin/users/{self.admin_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)
        self.assertIn("own account", body["detail"].lower())

        # Verify admin is still active.
        with self.TestingSessionLocal() as db:
            self.assertEqual(self._count_active_admins(db), 1)

    def test_deactivate_nonexistent_returns_404(self):
        code, body = self.client.patch(
            "/api/admin/users/99999/deactivate", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)

    def test_deactivate_already_inactive_no_audit_entry(self):
        with self.TestingSessionLocal() as db:
            user = User(
                email="already@example.edu",
                full_name="Already",
                password_hash=hash_password("Password123!"),
                role=UserRole.STAFF.value,
                is_active=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            target_id = user.id

            before = self._count_audit_logs(db, "admin.deactivated")

        code, _ = self.client.patch(
            f"/api/admin/users/{target_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.deactivated")
            self.assertEqual(after, before)

    # --- Change role ---

    def test_admin_can_change_role_staff_to_student(self):
        code, updated = self.client.patch(
            f"/api/admin/users/{self.staff_id}/role",
            {"role": "student"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["role"], UserRole.STUDENT.value)

        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.role_changed",
                    AuditLog.target_user_id == self.staff_id,
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertEqual(data["previous_role"], "staff")
            self.assertEqual(data["new_role"], "student")

    def test_admin_can_change_role_student_to_staff(self):
        code, updated = self.client.patch(
            f"/api/admin/users/{self.student_id}/role",
            {"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["role"], UserRole.STAFF.value)

    def test_self_role_change_rejected(self):
        code, body = self.client.patch(
            f"/api/admin/users/{self.admin_id}/role",
            {"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)
        self.assertIn("own role", body["detail"].lower())

    def test_cannot_create_admin_via_role_change(self):
        # Try to change a staff user to admin via role change endpoint.
        code, body = self.client.patch(
            f"/api/admin/users/{self.staff_id}/role",
            {"role": "admin"},
            headers=self._admin_headers(),
        )
        self.assertIn(code, (400, 422))

    def test_last_active_admin_cannot_be_demoted(self):
        """Self-demotion of the only remaining admin is rejected."""
        # Create a second admin, then deactivate it, leaving only self.admin_id.
        with self.TestingSessionLocal() as db:
            admin2 = User(
                email="admin3@example.edu",
                full_name="Admin Three",
                password_hash=hash_password("Password123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(admin2)
            db.commit()
            db.refresh(admin2)
            admin2_id = admin2.id

        # Deactivate admin2 (using admin1's token).
        code, _ = self.client.patch(
            f"/api/admin/users/{admin2_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        # Now self.admin_id is the last active admin. Self-demotion rejected.
        code, body = self.client.patch(
            f"/api/admin/users/{self.admin_id}/role",
            {"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)
        self.assertIn("own role", body["detail"].lower())

        # Verify admin is still admin and active.
        with self.TestingSessionLocal() as db:
            user = db.get(User, self.admin_id)
            self.assertEqual(user.role, UserRole.ADMIN.value)
            self.assertTrue(user.is_active)

    def test_change_role_nonexistent_returns_404(self):
        code, body = self.client.patch(
            "/api/admin/users/99999/role",
            {"role": "student"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)

    def test_change_role_same_role_no_audit_entry(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.role_changed")

        code, _ = self.client.patch(
            f"/api/admin/users/{self.staff_id}/role",
            {"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.role_changed")
            self.assertEqual(after, before)

    # --- Rejected operations create no audit records ---

    def test_rejected_deactivation_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.deactivated")

        code, _ = self.client.patch(
            f"/api/admin/users/{self.admin_id}/deactivate",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.deactivated")
            self.assertEqual(after, before)

    def test_rejected_role_change_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.role_changed")

        code, _ = self.client.patch(
            f"/api/admin/users/{self.admin_id}/role",
            {"role": "staff"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.role_changed")
            self.assertEqual(after, before)

    def test_duplicate_email_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.created")

        # First create succeeds.
        self.client.post(
            "/api/admin/users",
            {
                "email": "noaudit@example.edu",
                "full_name": "No Audit",
                "password": "StrongPassword123!",
            },
            headers=self._admin_headers(),
        )

        # Duplicate fails.
        code, _ = self.client.post(
            "/api/admin/users",
            {
                "email": "NOAUDIT@EXAMPLE.EDU",
                "full_name": "Duplicate",
                "password": "StrongPassword123!",
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.created")
            self.assertEqual(after, before + 1)  # Only the first one

    # --- Sensitive data not exposed ---

    def test_no_sensitive_data_in_responses(self):
        code, users = self.client.get(
            "/api/admin/users", headers=self._admin_headers()
        )
        self.assertEqual(code, 200)
        for u in users:
            self.assertNotIn("password_hash", u)
            self.assertNotIn("password", u)
            self.assertNotIn("token", u)
            self.assertNotIn("secret", u)

    def test_no_sensitive_data_in_audit_details(self):
        # Create a staff account and verify audit detail has no password.
        self.client.post(
            "/api/admin/users",
            {
                "email": "sensitive@example.edu",
                "full_name": "Sensitive",
                "password": "SecretPassword123!",
            },
            headers=self._admin_headers(),
        )

        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "admin.created"
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertNotIn("password", data)
            self.assertNotIn("password_hash", data)


if __name__ == "__main__":
    unittest.main()
