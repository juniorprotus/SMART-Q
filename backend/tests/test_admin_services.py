import json
import os
import sys
import tempfile
import unittest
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
    QueueTicket,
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


class AdminServiceTests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-jwt-signing-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_admin_services.db")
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
            student = User(
                email="student@example.edu",
                full_name="Regular Student",
                password_hash=hash_password("StudentPassword123!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            db.add_all([admin, staff, student])
            db.commit()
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

    def _count_audit_logs(self, db, action=None):
        stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        return db.scalar(stmt)

    def _count_assignments(self, db, service_id=None):
        stmt = select(func.count()).select_from(StaffServiceAssignment)
        if service_id is not None:
            stmt = stmt.where(StaffServiceAssignment.service_id == service_id)
        return db.scalar(stmt)

    def _create_service(self, name, description="", average_service_minutes=5):
        code, body = self.client.post(
            "/api/admin/services",
            {
                "name": name,
                "description": description,
                "average_service_minutes": average_service_minutes,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201, body)
        return body

    def _assign_staff(self, user_id, service_id):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": user_id, "service_id": service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201, body)
        return body

    def _create_ticket(self, service_id):
        code, body = self.client.post(
            "/api/tickets",
            {"service_id": service_id},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 201, body)
        return body

    # --- Creation ---

    def test_admin_can_create_service(self):
        code, created = self.client.post(
            "/api/admin/services",
            {
                "name": "Library Desk",
                "description": "Borrowing and returns",
                "average_service_minutes": 10,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201)
        self.assertEqual(created["name"], "Library Desk")
        self.assertEqual(created["description"], "Borrowing and returns")
        self.assertEqual(created["average_service_minutes"], 10)
        self.assertTrue(created["is_active"])
        self.assertEqual(created["assignments"], [])

        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "service.create",
                    AuditLog.actor_id == self.admin_id,
                    AuditLog.target_user_id.is_(None),
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertEqual(data["name"], "Library Desk")
            self.assertEqual(data["service_id"], created["id"])

    def test_create_service_duplicate_name_exact_conflict(self):
        self._create_service("Finance Office")
        code, body = self.client.post(
            "/api/admin/services",
            {
                "name": "Finance Office",
                "description": "dup",
                "average_service_minutes": 5,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        self.assertIn("already exists", body["detail"].lower())

    def test_create_service_duplicate_name_case_insensitive(self):
        self._create_service("Examination Office")
        code, body = self.client.post(
            "/api/admin/services",
            {
                "name": "examination OFFICE",
                "description": "dup",
                "average_service_minutes": 5,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        self.assertIn("already exists", body["detail"].lower())

    def test_create_service_rejects_invalid_inputs(self):
        cases = [
            {"name": "", "description": "", "average_service_minutes": 5},
            {"name": "   ", "description": "", "average_service_minutes": 5},
            {"name": "x" * 101, "description": "", "average_service_minutes": 5},
            {"name": "Valid", "description": "y" * 256, "average_service_minutes": 5},
            {"name": "Valid", "description": "", "average_service_minutes": 0},
            {"name": "Valid", "description": "", "average_service_minutes": 1441},
            {"name": "Valid", "description": "", "average_service_minutes": -3},
        ]
        for payload in cases:
            code, body = self.client.post(
                "/api/admin/services", payload, headers=self._admin_headers()
            )
            self.assertEqual(
                code,
                422,
                f"expected 422 for {payload}, got {code}: {body}",
            )

    def test_create_service_rejects_unknown_field(self):
        code, body = self.client.post(
            "/api/admin/services",
            {
                "name": "Extra Field",
                "description": "",
                "average_service_minutes": 5,
                "unexpected": True,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 422)

    # --- Updates ---

    def test_admin_can_update_service(self):
        created = self._create_service(
            "Finance Office", "Old description", 5
        )
        code, updated = self.client.patch(
            f"/api/admin/services/{created['id']}",
            {
                "name": "Finance & Ops",
                "description": "New description",
                "average_service_minutes": 12,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["name"], "Finance & Ops")
        self.assertEqual(updated["description"], "New description")
        self.assertEqual(updated["average_service_minutes"], 12)

        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "service.update",
                    AuditLog.actor_id == self.admin_id,
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertEqual(data["service_id"], created["id"])
            self.assertIn("changes", data)
            self.assertEqual(
                data["changes"]["average_service_minutes"], 12
            )

    def test_update_service_rejects_empty_body(self):
        created = self._create_service("Finance Office")
        code, body = self.client.patch(
            f"/api/admin/services/{created['id']}",
            {},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 422)
        self.assertIn("at least one field", json.dumps(body).lower())

    def test_update_service_duplicate_name_conflict(self):
        self._create_service("Finance Office")
        other = self._create_service("Academic Registry")
        code, body = self.client.patch(
            f"/api/admin/services/{other['id']}",
            {"name": "Finance Office"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        self.assertIn("already exists", body["detail"].lower())

    def test_update_service_keeps_own_name_without_conflict(self):
        created = self._create_service("Finance Office", "desc", 5)
        code, updated = self.client.patch(
            f"/api/admin/services/{created['id']}",
            {"name": "Finance Office"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["name"], "Finance Office")

    def test_update_service_nonexistent_returns_404(self):
        code, body = self.client.patch(
            "/api/admin/services/99999",
            {"description": "x"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)
        self.assertIn("not found", body["detail"].lower())

    # --- Activation / deactivation ---

    def test_deactivate_and_activate_service(self):
        created = self._create_service("ICT Support", "helpdesk", 10)

        code, deactivated = self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertFalse(deactivated["is_active"])

        with self.TestingSessionLocal() as db:
            self.assertEqual(
                self._count_audit_logs(db, "service.deactivate"), 1
            )

        code, activated = self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": True},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertTrue(activated["is_active"])

        with self.TestingSessionLocal() as db:
            self.assertEqual(
                self._count_audit_logs(db, "service.activate"), 1
            )

    def test_set_status_nonexistent_returns_404(self):
        code, body = self.client.patch(
            "/api/admin/services/99999/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)

    def test_set_status_rejects_non_boolean(self):
        created = self._create_service("ICT Support")
        code, body = self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": "yes"},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 422)

    # --- Listing ---

    def test_admin_list_includes_inactive_services(self):
        active = self._create_service("Active Service")
        inactive = self._create_service("Inactive Service")
        self.client.patch(
            f"/api/admin/services/{inactive['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )

        code, services = self.client.get(
            "/api/admin/services", headers=self._admin_headers()
        )
        self.assertEqual(code, 200)
        by_id = {item["id"]: item for item in services}
        self.assertIn(active["id"], by_id)
        self.assertIn(inactive["id"], by_id)
        self.assertTrue(by_id[active["id"]]["is_active"])
        self.assertFalse(by_id[inactive["id"]]["is_active"])

    def test_admin_list_includes_assignment_summaries(self):
        created = self._create_service("Finance Office")
        assignment = self._assign_staff(self.staff_id, created["id"])

        code, services = self.client.get(
            "/api/admin/services", headers=self._admin_headers()
        )
        self.assertEqual(code, 200)
        item = next(s for s in services if s["id"] == created["id"])
        self.assertEqual(len(item["assignments"]), 1)
        summary = item["assignments"][0]
        self.assertEqual(summary["assignment_id"], assignment["assignment_id"])
        self.assertEqual(summary["user_id"], self.staff_id)
        self.assertEqual(summary["email"], "staff@example.edu")
        self.assertEqual(summary["full_name"], "Queue Staff")
        self.assertEqual(summary["role"], UserRole.STAFF.value)

    def test_public_services_excludes_inactive(self):
        active = self._create_service("Active Public Service")
        inactive = self._create_service("Hidden Public Service")
        self.client.patch(
            f"/api/admin/services/{inactive['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )

        code, services = self.client.get("/api/services")
        self.assertEqual(code, 200)
        ids = {item["id"] for item in services}
        self.assertIn(active["id"], ids)
        self.assertNotIn(inactive["id"], ids)

    # --- Ticket / assignment preservation & queue lifecycle ---

    def test_deactivate_preserves_tickets_and_assignments(self):
        created = self._create_service("Finance Office")
        self._assign_staff(self.staff_id, created["id"])
        ticket = self._create_ticket(created["id"])

        code, deactivated = self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertFalse(deactivated["is_active"])

        # Assignment remains intact.
        with self.TestingSessionLocal() as db:
            self.assertEqual(
                self._count_assignments(db, created["id"]), 1
            )
            ticket_row = db.scalar(
                select(QueueTicket).where(
                    QueueTicket.ticket_number == ticket["ticket_number"]
                )
            )
            self.assertIsNotNone(ticket_row)
            self.assertEqual(ticket_row.status, "waiting")

        # Existing ticket remains accessible to its owner.
        code, fetched = self.client.get(
            f"/api/tickets/{ticket['ticket_number']}",
            headers=self._student_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(fetched["ticket_number"], ticket["ticket_number"])

        # Student cannot create a new ticket for the inactive service.
        code, body = self.client.post(
            "/api/tickets",
            {"service_id": created["id"]},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 404)

    def test_staff_can_call_next_on_inactive_service(self):
        created = self._create_service("Finance Office")
        self._assign_staff(self.staff_id, created["id"])
        ticket = self._create_ticket(created["id"])

        self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )

        code, called = self.client.post(
            f"/api/services/{created['id']}/call-next",
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(called["ticket_number"], ticket["ticket_number"])
        self.assertEqual(called["status"], "serving")

    def test_reactivation_restores_ticket_creation(self):
        created = self._create_service("Finance Office")
        self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": False},
            headers=self._admin_headers(),
        )
        code, _ = self.client.post(
            "/api/tickets",
            {"service_id": created["id"]},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 404)

        self.client.patch(
            f"/api/admin/services/{created['id']}/status",
            {"is_active": True},
            headers=self._admin_headers(),
        )
        code, ticket = self.client.post(
            "/api/tickets",
            {"service_id": created["id"]},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 201)
        self.assertIsNotNone(ticket["ticket_number"])

    # --- Authorization ---

    def test_non_admin_cannot_access_admin_services(self):
        for headers in (self._staff_headers(), self._student_headers()):
            code, body = self.client.get(
                "/api/admin/services", headers=headers
            )
            self.assertEqual(code, 403)

    def test_unauthenticated_cannot_access_admin_services(self):
        code, body = self.client.get("/api/admin/services")
        self.assertEqual(code, 401)

    def test_non_admin_cannot_create_service(self):
        code, body = self.client.post(
            "/api/admin/services",
            {
                "name": "Nope",
                "description": "",
                "average_service_minutes": 5,
            },
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 403)

    # --- Audit atomicity on rejected requests ---

    def test_rejected_create_creates_no_audit(self):
        self._create_service("Finance Office")
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "service.create")
        code, _ = self.client.post(
            "/api/admin/services",
            {
                "name": "finance office",
                "description": "",
                "average_service_minutes": 5,
            },
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "service.create")
        self.assertEqual(before, after)

    def test_rejected_update_creates_no_audit(self):
        created = self._create_service("Finance Office")
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "service.update")
        code, _ = self.client.patch(
            f"/api/admin/services/{created['id']}",
            {},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 422)
        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "service.update")
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()