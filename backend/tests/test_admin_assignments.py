import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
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
    QueueTicket,
    Service,
    StaffServiceAssignment,
    TicketStatus,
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

    def get(self, path, params=None, headers=None):
        return self.request("GET", path, params=params, headers=headers)

    def post(self, path, json_body=None, headers=None):
        return self.request("POST", path, json_body=json_body, headers=headers)

    def delete(self, path, headers=None):
        return self.request("DELETE", path, headers=headers)


class AdminAssignmentAPITests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-assign-jwt-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_assign.db")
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

        # Seed an admin, staff, and student.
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
            inactive_staff = User(
                email="inactive.staff@example.edu",
                full_name="Inactive Staff",
                password_hash=hash_password("Password123!"),
                role=UserRole.STAFF.value,
                is_active=False,
            )
            student = User(
                email="student@example.edu",
                full_name="Regular Student",
                password_hash=hash_password("StudentPassword123!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            exam_service = Service(
                name="Examination Office",
                description="Exam enquiries",
                average_service_minutes=5,
                is_active=True,
            )
            inactive_service = Service(
                name="Closed Service",
                description="No longer operating",
                average_service_minutes=5,
                is_active=False,
            )
            db.add_all(
                [admin, staff, inactive_staff, student, exam_service, inactive_service]
            )
            db.commit()
            db.refresh(admin)
            db.refresh(staff)
            db.refresh(inactive_staff)
            db.refresh(student)
            db.refresh(exam_service)
            db.refresh(inactive_service)

            self.admin_id = admin.id
            self.staff_id = staff.id
            self.inactive_staff_id = inactive_staff.id
            self.student_id = student.id
            self.exam_service_id = exam_service.id
            self.inactive_service_id = inactive_service.id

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

    def _count_assignments(self, db, user_id=None, service_id=None):
        stmt = select(func.count()).select_from(StaffServiceAssignment)
        if user_id is not None:
            stmt = stmt.where(StaffServiceAssignment.user_id == user_id)
        if service_id is not None:
            stmt = stmt.where(StaffServiceAssignment.service_id == service_id)
        return db.scalar(stmt)

    def _count_audit_logs(self, db, action=None):
        stmt = select(func.count()).select_from(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        return db.scalar(stmt)

    # --- Authentication / authorization ---

    def test_unauthenticated_list_assignments_rejected(self):
        code, _ = self.client.get(
            f"/api/admin/users/{self.staff_id}/assignments"
        )
        self.assertEqual(code, 401)

    def test_unauthenticated_assign_rejected(self):
        code, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
        )
        self.assertEqual(code, 401)

    def test_unauthenticated_remove_assignment_rejected(self):
        code, _ = self.client.delete("/api/admin/assignments/1")
        self.assertEqual(code, 401)

    def test_student_cannot_list_assignments(self):
        code, _ = self.client.get(
            f"/api/admin/users/{self.staff_id}/assignments",
            headers=self._student_headers(),
        )
        self.assertEqual(code, 403)

    def test_student_cannot_assign(self):
        code, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
            headers=self._student_headers(),
        )
        self.assertEqual(code, 403)

    def test_staff_cannot_manage_assignments(self):
        code, _ = self.client.get(
            f"/api/admin/users/{self.staff_id}/assignments",
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 403)

    # --- List assignments ---

    def test_admin_can_list_assignments_empty(self):
        code, assignments = self.client.get(
            f"/api/admin/users/{self.staff_id}/assignments",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(assignments, [])

    def test_list_assignments_missing_user_404(self):
        code, body = self.client.get(
            "/api/admin/users/99999/assignments", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)
        self.assertIn("not found", body["detail"].lower())

    def test_list_assignments_for_student_rejected(self):
        code, body = self.client.get(
            f"/api/admin/users/{self.student_id}/assignments",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 403)

    def test_admin_can_list_assignments_with_data(self):
        # First create an assignment via direct DB insert.
        with self.TestingSessionLocal() as db:
            assignment = StaffServiceAssignment(
                user_id=self.staff_id, service_id=self.exam_service_id
            )
            db.add(assignment)
            db.commit()
            db.refresh(assignment)
            assignment_id = assignment.id

        code, assignments = self.client.get(
            f"/api/admin/users/{self.staff_id}/assignments",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(assignments), 1)
        self.assertEqual(assignments[0]["assignment_id"], assignment_id)
        self.assertEqual(assignments[0]["user_id"], self.staff_id)
        self.assertEqual(assignments[0]["service_id"], self.exam_service_id)
        self.assertEqual(assignments[0]["service_name"], "Examination Office")
        self.assertTrue(assignments[0]["service_is_active"])

    # --- Assign staff to service ---

    def test_admin_can_assign_staff_to_service(self):
        code, created = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201)
        self.assertEqual(created["user_id"], self.staff_id)
        self.assertEqual(created["service_id"], self.exam_service_id)
        self.assertEqual(created["service_name"], "Examination Office")
        self.assertTrue(created["service_is_active"])
        self.assertIsInstance(created["assignment_id"], int)

        # Verify assignment exists in DB.
        with self.TestingSessionLocal() as db:
            assignment = db.scalar(
                select(StaffServiceAssignment).where(
                    StaffServiceAssignment.id == created["assignment_id"]
                )
            )
            self.assertIsNotNone(assignment)
            self.assertEqual(assignment.user_id, self.staff_id)
            self.assertEqual(assignment.service_id, self.exam_service_id)

        # Verify audit record created.
        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "staff_assignment.create",
                    AuditLog.target_user_id == self.staff_id,
                )
            )
            self.assertIsNotNone(audit)
            self.assertEqual(audit.actor_id, self.admin_id)
            data = json.loads(audit.detail)
            self.assertEqual(data["user_id"], self.staff_id)
            self.assertEqual(data["service_id"], self.exam_service_id)
            self.assertEqual(data["service_name"], "Examination Office")
            self.assertNotIn("password", data)
            self.assertNotIn("password_hash", data)

    def test_assign_duplicate_returns_409(self):
        # Create first assignment.
        with self.TestingSessionLocal() as db:
            assignment = StaffServiceAssignment(
                user_id=self.staff_id, service_id=self.exam_service_id
            )
            db.add(assignment)
            db.commit()

        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        self.assertIn("already assigned", body["detail"].lower())

    def test_assign_missing_staff_404(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": 99999, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)

    def test_assign_missing_service_404(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": 99999},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)

    def test_assign_inactive_service_rejected(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.inactive_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)
        self.assertIn("inactive", body["detail"].lower())

    def test_assign_inactive_staff_rejected(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.inactive_staff_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 400)

    def test_assign_student_rejected(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.student_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 400)

    def test_assign_admin_rejected(self):
        code, body = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.admin_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 400)

    # --- Remove assignment ---

    def test_admin_can_remove_assignment(self):
        with self.TestingSessionLocal() as db:
            assignment = StaffServiceAssignment(
                user_id=self.staff_id, service_id=self.exam_service_id
            )
            db.add(assignment)
            db.commit()
            db.refresh(assignment)
            assignment_id = assignment.id

        code, _ = self.client.delete(
            f"/api/admin/assignments/{assignment_id}",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 204)

        # Verify assignment removed from DB.
        with self.TestingSessionLocal() as db:
            assignment = db.scalar(
                select(StaffServiceAssignment).where(
                    StaffServiceAssignment.id == assignment_id
                )
            )
            self.assertIsNone(assignment)

        # Verify audit record created.
        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "staff_assignment.delete",
                    AuditLog.target_user_id == self.staff_id,
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertEqual(data["user_id"], self.staff_id)
            self.assertEqual(data["service_id"], self.exam_service_id)

    def test_remove_missing_assignment_404(self):
        code, body = self.client.delete(
            "/api/admin/assignments/99999", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)

    # --- Rejected operations create no audit records ---

    def test_rejected_assign_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "staff_assignment.create")

        code, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": 99999, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "staff_assignment.create")
            self.assertEqual(after, before)

    def test_rejected_remove_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            before = self._count_audit_logs(db, "staff_assignment.delete")

        code, _ = self.client.delete(
            "/api/admin/assignments/99999", headers=self._admin_headers()
        )
        self.assertEqual(code, 404)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "staff_assignment.delete")
            self.assertEqual(after, before)

    def test_duplicate_assign_creates_no_audit(self):
        with self.TestingSessionLocal() as db:
            assignment = StaffServiceAssignment(
                user_id=self.staff_id, service_id=self.exam_service_id
            )
            db.add(assignment)
            db.commit()
            before = self._count_audit_logs(db, "staff_assignment.create")

        code, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 409)

        with self.TestingSessionLocal() as db:
            after = self._count_audit_logs(db, "staff_assignment.create")
            self.assertEqual(after, before)

    # --- Sensitive data not in audit ---

    def test_no_sensitive_data_in_audit_details(self):
        code, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_id, "service_id": self.exam_service_id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201)

        with self.TestingSessionLocal() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "staff_assignment.create"
                )
            )
            self.assertIsNotNone(audit)
            data = json.loads(audit.detail)
            self.assertNotIn("password", data)
            self.assertNotIn("password_hash", data)
            self.assertNotIn("token", data)
            self.assertNotIn("secret", data)

    # --- Removing assignment does not affect queue tickets ---

    def test_remove_assignment_does_not_affect_tickets(self):
        with self.TestingSessionLocal() as db:
            assignment = StaffServiceAssignment(
                user_id=self.staff_id, service_id=self.exam_service_id
            )
            db.add(assignment)
            ticket = QueueTicket(
                ticket_number="SQ-01-TICKET1",
                service_id=self.exam_service_id,
                user_id=self.staff_id,
                status=TicketStatus.WAITING.value,
            )
            db.add(ticket)
            db.commit()
            db.refresh(assignment)
            db.refresh(ticket)
            assignment_id = assignment.id
            ticket_number = ticket.ticket_number

        code, _ = self.client.delete(
            f"/api/admin/assignments/{assignment_id}",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 204)

        # Ticket still exists.
        with self.TestingSessionLocal() as db:
            ticket_row = db.scalar(
                select(QueueTicket).where(
                    QueueTicket.ticket_number == ticket_number
                )
            )
            self.assertIsNotNone(ticket_row)
            self.assertEqual(ticket_row.user_id, self.staff_id)


if __name__ == "__main__":
    unittest.main()
