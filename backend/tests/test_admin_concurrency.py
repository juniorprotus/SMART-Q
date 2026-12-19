import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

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
    StaffServiceAssignment,
    User,
    UserRole,
)
from app.security import (  # noqa: E402
    create_access_token,
    hash_password,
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
        import json as _json
        from urllib.parse import urlencode

        import anyio

        query_string = urlencode(params or {}, doseq=True).encode("utf-8")
        body_bytes = (
            _json.dumps(json_body).encode("utf-8")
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
                parsed = _json.loads(raw) if raw else ""
            except _json.JSONDecodeError:
                parsed = raw
            return status_code, parsed

        return anyio.run(_call)

    def patch(self, path, json_body=None, headers=None):
        return self.request("PATCH", path, json_body=json_body, headers=headers)

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers)

    def post(self, path, json_body=None, headers=None):
        return self.request("POST", path, json_body=json_body, headers=headers)

    def delete(self, path, headers=None):
        return self.request("DELETE", path, headers=headers)


class AdminConcurrencyTests(unittest.TestCase):
    """Concurrency safety tests using file-backed temporary SQLite databases.

    Multiple threads issue concurrent ASGI requests against the same database.
    SQLite serializes writes via BEGIN IMMEDIATE; the invariant is that at
    least one active administrator must always remain.
    """

    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-jwt-signing-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        # File-backed SQLite (not :memory:) so threads share the same database.
        self.db_path = os.path.join(self.temp_dir.name, "test_admin_concurrency.db")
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

        # Seed two active administrators.
        with self.TestingSessionLocal() as db:
            admin1 = User(
                email="admin1@example.edu",
                full_name="Admin One",
                password_hash=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            admin2 = User(
                email="admin2@example.edu",
                full_name="Admin Two",
                password_hash=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add_all([admin1, admin2])
            db.commit()
            db.refresh(admin1)
            db.refresh(admin2)
            self.admin1_id = admin1.id
            self.admin2_id = admin2.id

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = AuthASGITestClient(app)

        self.admin1_token = create_access_token(
            user_id=self.admin1_id, role=UserRole.ADMIN.value
        )
        self.admin2_token = create_access_token(
            user_id=self.admin2_id, role=UserRole.ADMIN.value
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

    # --- Concurrent deactivation race ---

    def test_concurrent_deactivation_preserves_at_least_one_admin(self):
        """Two admins concurrently deactivate each other; >=1 admin remains."""

        def deactivate_other(token, target_id):
            return self.client.patch(
                f"/api/admin/users/{target_id}/deactivate",
                headers={"Authorization": f"Bearer {token}"},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(
                deactivate_other, self.admin1_token, self.admin2_id
            )
            future2 = executor.submit(
                deactivate_other, self.admin2_token, self.admin1_id
            )
            result1 = future1.result()
            result2 = future2.result()

        # Exactly one should succeed (200), the other either gets 503 (lock
        # contention) or 403 (last-admin check after the first committed).
        success_codes = [r[0] for r in (result1, result2) if r[0] == 200]
        self.assertEqual(len(success_codes), 1, f"Unexpected results: {result1}, {result2}")

        with self.TestingSessionLocal() as db:
            self.assertGreaterEqual(self._count_active_admins(db), 1)

    # --- Concurrent demotion race ---

    def test_concurrent_demotion_preserves_at_least_one_admin(self):
        """Two admins concurrently demote each other; >=1 admin remains."""

        def demote_other(token, target_id):
            return self.client.patch(
                f"/api/admin/users/{target_id}/role",
                {"role": "staff"},
                headers={"Authorization": f"Bearer {token}"},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(
                demote_other, self.admin1_token, self.admin2_id
            )
            future2 = executor.submit(
                demote_other, self.admin2_token, self.admin1_id
            )
            result1 = future1.result()
            result2 = future2.result()

        success_codes = [r[0] for r in (result1, result2) if r[0] == 200]
        self.assertEqual(len(success_codes), 1, f"Unexpected results: {result1}, {result2}")

        with self.TestingSessionLocal() as db:
            self.assertGreaterEqual(self._count_active_admins(db), 1)

    # --- Lock contention produces HTTP 503 ---

    def test_lock_contention_returns_http_503(self):
        """When one connection holds BEGIN IMMEDIATE, another gets 503 or 403."""

        def deactivate_admin2(token):
            return self.client.patch(
                f"/api/admin/users/{self.admin2_id}/deactivate",
                headers={"Authorization": f"Bearer {token}"},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(deactivate_admin2, self.admin1_token)
            future2 = executor.submit(deactivate_admin2, self.admin2_token)
            result1 = future1.result()
            result2 = future2.result()

        # At least one must fail (503 lock contention or 403 last-admin).
        failure_codes = [r[0] for r in (result1, result2) if r[0] != 200]
        self.assertGreaterEqual(
            len(failure_codes),
            1,
            f"Expected at least one failure, got: {result1}, {result2}",
        )
        # Any failure code must be 503 or 403/409.
        for code, _ in (result1, result2):
            if code != 200:
                self.assertIn(code, (403, 409, 503))

        with self.TestingSessionLocal() as db:
            self.assertGreaterEqual(self._count_active_admins(db), 1)

    # --- Subsequent request sees committed state ---

    def test_subsequent_request_sees_committed_state(self):
        """After deactivation, a new request sees the user as inactive."""

        code, _ = self.client.patch(
            f"/api/admin/users/{self.admin2_id}/deactivate",
            headers={"Authorization": f"Bearer {self.admin1_token}"},
        )
        self.assertEqual(code, 200)

        # Verify via database that the user is inactive.
        with self.TestingSessionLocal() as db:
            user = db.get(User, self.admin2_id)
            self.assertFalse(user.is_active)
            self.assertEqual(self._count_active_admins(db), 1)

    # --- Rejected operations create no audit records ---

    def test_rejected_concurrent_deactivation_no_partial_audit(self):
        """A rejected concurrent deactivation leaves no partial audit record."""

        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "admin.deactivated")

        def deactivate_self(token, target_id):
            return self.client.patch(
                f"/api/admin/users/{target_id}/deactivate",
                headers={"Authorization": f"Bearer {token}"},
            )

        # Both admins try to deactivate themselves (should be rejected).
        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(
                deactivate_self, self.admin1_token, self.admin1_id
            )
            future2 = executor.submit(
                deactivate_self, self.admin2_token, self.admin2_id
            )
            result1 = future1.result()
            result2 = future2.result()

        self.assertEqual(result1[0], 403)
        self.assertEqual(result2[0], 403)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "admin.deactivated")
            self.assertEqual(after, before)  # No audit entries from rejected ops

        with self.TestingSessionLocal() as db:
            self.assertEqual(self._count_active_admins(db), 2)


class AssignmentConcurrencyTests(unittest.TestCase):
    """Concurrency tests for staff service assignment management."""

    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-assign-conc-jwt-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_assign_conc.db")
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
            service = Service(
                name="Examination Office",
                description="Exam enquiries",
                average_service_minutes=5,
                is_active=True,
            )
            db.add_all([admin, staff, service])
            db.commit()
            db.refresh(admin)
            db.refresh(staff)
            db.refresh(service)
            self.admin_id = admin.id
            self.staff_id = staff.id
            self.service_id = service.id

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = AuthASGITestClient(app)

        self.admin_token = create_access_token(
            user_id=self.admin_id, role=UserRole.ADMIN.value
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

    def _count_assignments(self, db):
        return db.scalar(select(func.count()).select_from(StaffServiceAssignment))

    def _count_audit_logs(self, db, action=None):
        stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        return db.scalar(stmt)

    def test_concurrent_duplicate_assignment_only_one_succeeds(self):
        """Two concurrent requests for the same assignment: exactly one succeeds."""

        def assign(token):
            return self.client.post(
                "/api/admin/assignments",
                {"user_id": self.staff_id, "service_id": self.service_id},
                headers={"Authorization": f"Bearer {token}"},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(assign, self.admin_token)
            future2 = executor.submit(assign, self.admin_token)
            result1 = future1.result()
            result2 = future2.result()

        success_codes = [r[0] for r in (result1, result2) if r[0] == 201]
        self.assertEqual(
            len(success_codes),
            1,
            f"Expected exactly one success, got: {result1}, {result2}",
        )

        failure_codes = [r[0] for r in (result1, result2) if r[0] != 201]
        self.assertEqual(len(failure_codes), 1)
        self.assertIn(failure_codes[0], (409, 503))

        with self.TestingSessionLocal() as db:
            self.assertEqual(self._count_assignments(db), 1)
            self.assertEqual(
                self._count_audit_logs(db, "staff_assignment.create"), 1
            )

    def test_concurrent_assign_and_remove_consistent_state(self):
        """Concurrent assign then remove leaves consistent state."""

        def assign(token):
            return self.client.post(
                "/api/admin/assignments",
                {"user_id": self.staff_id, "service_id": self.service_id},
                headers={"Authorization": f"Bearer {token}"},
            )

        # First, create an assignment sequentially.
        code, created = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.service_id},
            headers={"Authorization": f"Bearer {self.admin_token}"},
        )
        self.assertEqual(code, 201)
        assignment_id = created["assignment_id"]

        def remove(token, aid):
            return self.client.delete(
                f"/api/admin/assignments/{aid}",
                headers={"Authorization": f"Bearer {token}"},
            )

        # Now concurrently try to remove it and re-assign it.
        with ThreadPoolExecutor(max_workers=2) as executor:
            future1 = executor.submit(remove, self.admin_token, assignment_id)
            future2 = executor.submit(assign, self.admin_token)
            result1 = future1.result()
            result2 = future2.result()

        # One should succeed (removal), the other either succeeds (re-assign)
        # or gets 409 (duplicate) or 404 (assignment already removed).
        codes = sorted([result1[0], result2[0]])
        self.assertTrue(
            all(c in (200, 204, 201, 404, 409, 503) for c in codes),
            f"Unexpected codes: {codes}",
        )

        with self.TestingSessionLocal() as db:
            # State must be consistent: either 0 or 1 assignment, never 2.
            count = self._count_assignments(db)
            self.assertIn(count, (0, 1))

            # Audit records should match assignments count for create/delete.
            create_count = self._count_audit_logs(
                db, "staff_assignment.create"
            )
            delete_count = self._count_audit_logs(
                db, "staff_assignment.delete"
            )
            # One sequential create always happened. The concurrent re-assign
            # either succeeds (removal ran first, assignment was gone) adding a
            # second create audit, or is rejected as a duplicate (assign ran
            # first while the assignment still existed) adding none. Both
            # outcomes are valid; rejected operations create no audit records.
            self.assertIn(create_count, (1, 2))
            self.assertEqual(delete_count, 1)  # one removal always succeeded
            # Consistency: a successful re-assign leaves exactly one
            # assignment; a rejected duplicate leaves zero (the removal took
            # the only one).
            if create_count == 2:
                self.assertEqual(count, 1)
            else:
                self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
