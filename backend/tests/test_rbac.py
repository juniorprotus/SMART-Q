import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

import anyio
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app, ensure_queue_indexes  # noqa: E402
from app.models import (  # noqa: E402
    QueueTicket,
    Service,
    StaffServiceAssignment,
    TicketStatus,
    User,
    UserRole,
)
from app.security import create_access_token, hash_password  # noqa: E402


class RBACASGITestClient:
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

    def get(self, path: str, params: dict | None = None, headers: dict | None = None):
        return self.request("GET", path, params=params, headers=headers)

    def post(self, path: str, json_body: dict | None = None, headers: dict | None = None):
        return self.request("POST", path, json_body=json_body, headers=headers)

    def patch(self, path: str, json_body: dict | None = None, headers: dict | None = None):
        return self.request("PATCH", path, json_body=json_body, headers=headers)

    def delete(self, path: str, headers: dict | None = None):
        return self.request("DELETE", path, headers=headers)


class RBACEnforcementTests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-rbac-jwt-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_rbac.db")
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
            self.exam_service = Service(
                name="Examination Office",
                description="Exam enquiries",
                average_service_minutes=5,
                is_active=True,
            )
            self.finance_service = Service(
                name="Finance Office",
                description="Fee enquiries",
                average_service_minutes=7,
                is_active=True,
            )

            self.student_a = User(
                email="student.a@example.edu",
                full_name="Student A",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            self.student_b = User(
                email="student.b@example.edu",
                full_name="Student B",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            self.exam_staff = User(
                email="staff.exam@example.edu",
                full_name="Exam Staff",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            self.unassigned_staff = User(
                email="staff.none@example.edu",
                full_name="Unassigned Staff",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            self.admin_user = User(
                email="admin@example.edu",
                full_name="System Admin",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            self.inactive_student = User(
                email="inactive.student@example.edu",
                full_name="Inactive Student",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STUDENT.value,
                is_active=False,
            )
            self.inactive_staff = User(
                email="inactive.staff@example.edu",
                full_name="Inactive Staff",
                password_hash=hash_password("Pass1234!"),
                role=UserRole.STAFF.value,
                is_active=False,
            )
            db.add_all(
                [
                    self.exam_service,
                    self.finance_service,
                    self.student_a,
                    self.student_b,
                    self.exam_staff,
                    self.unassigned_staff,
                    self.admin_user,
                    self.inactive_student,
                    self.inactive_staff,
                ]
            )
            db.flush()
            db.add_all(
                [
                    StaffServiceAssignment(
                        user_id=self.exam_staff.id,
                        service_id=self.exam_service.id,
                    ),
                    StaffServiceAssignment(
                        user_id=self.inactive_staff.id,
                        service_id=self.exam_service.id,
                    ),
                ]
            )
            self.legacy_ticket = QueueTicket(
                ticket_number="SQ-01-LEGACY1",
                service_id=self.exam_service.id,
                user_id=None,
                status=TicketStatus.WAITING.value,
            )
            db.add(self.legacy_ticket)
            db.commit()
            for obj in (
                self.exam_service,
                self.finance_service,
                self.student_a,
                self.student_b,
                self.exam_staff,
                self.unassigned_staff,
                self.admin_user,
                self.inactive_student,
                self.inactive_staff,
                self.legacy_ticket,
            ):
                db.refresh(obj)

        self.student_a_headers = self._auth_headers(self.student_a)
        self.student_b_headers = self._auth_headers(self.student_b)
        self.exam_staff_headers = self._auth_headers(self.exam_staff)
        self.unassigned_staff_headers = self._auth_headers(self.unassigned_staff)
        self.admin_headers = self._auth_headers(self.admin_user)

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = RBACASGITestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()
        if self._prev_secret is None:
            os.environ.pop("SECRET_KEY", None)
        else:
            os.environ["SECRET_KEY"] = self._prev_secret
        get_settings.cache_clear()

    def _auth_headers(self, user: User) -> dict[str, str]:
        token = create_access_token(user_id=user.id, role=user.role)
        return {"Authorization": f"Bearer {token}"}

    def test_unauthenticated_and_invalid_tokens_return_401(self):
        expired_token = create_access_token(
            user_id=self.student_a.id,
            role=UserRole.STUDENT.value,
            expires_delta=timedelta(minutes=-5),
        )
        header_sets = [
            None,
            {"Authorization": "Bearer invalid.jwt.token"},
            {"Authorization": f"Bearer {expired_token}"},
        ]

        for headers in header_sets:
            code, _ = self.client.post(
                "/api/tickets",
                {"service_id": self.exam_service.id},
                headers=headers,
            )
            self.assertEqual(code, 401)

            code, _ = self.client.get("/api/tickets/my", headers=headers)
            self.assertEqual(code, 401)

            code, _ = self.client.get("/api/tickets", headers=headers)
            self.assertEqual(code, 401)

            code, _ = self.client.get(
                f"/api/tickets/{self.legacy_ticket.ticket_number}",
                headers=headers,
            )
            self.assertEqual(code, 401)

            code, _ = self.client.post(
                f"/api/services/{self.exam_service.id}/call-next",
                headers=headers,
            )
            self.assertEqual(code, 401)

            code, _ = self.client.patch(
                f"/api/tickets/{self.legacy_ticket.ticket_number}/complete",
                headers=headers,
            )
            self.assertEqual(code, 401)

            code, _ = self.client.patch(
                f"/api/tickets/{self.legacy_ticket.ticket_number}/cancel",
                headers=headers,
            )
            self.assertEqual(code, 401)

    def test_inactive_users_cannot_access_protected_endpoints(self):
        inactive_student_headers = self._auth_headers(self.inactive_student)
        inactive_staff_headers = self._auth_headers(self.inactive_staff)

        code, _ = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=inactive_student_headers,
        )
        self.assertEqual(code, 401)

        code, _ = self.client.get(
            "/api/tickets/my", headers=inactive_student_headers
        )
        self.assertEqual(code, 401)

        code, _ = self.client.get("/api/tickets", headers=inactive_staff_headers)
        self.assertEqual(code, 401)

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=inactive_staff_headers,
        )
        self.assertEqual(code, 401)

    def test_jwt_role_claim_cannot_override_database_role(self):
        # Issue a JWT claiming admin role for a user whose DB role is student.
        spoofed_token = create_access_token(
            user_id=self.student_a.id,
            role=UserRole.ADMIN.value,
        )
        spoofed_headers = {"Authorization": f"Bearer {spoofed_token}"}

        code, _ = self.client.get("/api/tickets", headers=spoofed_headers)
        self.assertEqual(code, 403)

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=spoofed_headers,
        )
        self.assertEqual(code, 403)

    def test_student_permissions_ownership_and_isolation(self):
        # Staff and admin cannot use student ticket-creation endpoints.
        for non_student_headers in (self.exam_staff_headers, self.admin_headers):
            code, _ = self.client.post(
                "/api/tickets",
                {"service_id": self.exam_service.id},
                headers=non_student_headers,
            )
            self.assertEqual(code, 403)

            code, _ = self.client.get(
                "/api/tickets/my", headers=non_student_headers
            )
            self.assertEqual(code, 403)

        # Student A creates a ticket; forged user_id in body is ignored.
        code, created_a = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id, "user_id": self.student_b.id},
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 201)

        with self.TestingSessionLocal() as db:
            row = db.scalar(
                select(QueueTicket).where(
                    QueueTicket.ticket_number == created_a["ticket_number"]
                )
            )
            self.assertIsNotNone(row)
            self.assertEqual(row.user_id, self.student_a.id)

        # Student B creates a ticket.
        code, created_b = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_b_headers,
        )
        self.assertEqual(code, 201)

        # /api/tickets/my returns only the authenticated student's own tickets.
        code, my_a = self.client.get(
            "/api/tickets/my", headers=self.student_a_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in my_a],
            [created_a["ticket_number"]],
        )

        code, my_b = self.client.get(
            "/api/tickets/my", headers=self.student_b_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in my_b],
            [created_b["ticket_number"]],
        )

        # Student A can view own ticket, not Student B's, not legacy user_id=None.
        code, _ = self.client.get(
            f"/api/tickets/{created_a['ticket_number']}",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 200)

        code, _ = self.client.get(
            f"/api/tickets/{created_b['ticket_number']}",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.get(
            f"/api/tickets/{self.legacy_ticket.ticket_number}",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 403)

        # Student A cannot access staff queue operations.
        code, _ = self.client.get(
            "/api/tickets", headers=self.student_a_headers
        )
        self.assertEqual(code, 403)

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.patch(
            f"/api/tickets/{created_b['ticket_number']}/complete",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.patch(
            f"/api/tickets/{created_b['ticket_number']}/cancel",
            headers=self.student_a_headers,
        )
        self.assertEqual(code, 403)

    def test_staff_service_assignment_and_url_tampering_protection(self):
        _, exam_t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_a_headers,
        )
        _, exam_t2 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_b_headers,
        )
        _, finance_t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.finance_service.id},
            headers=self.student_a_headers,
        )

        # Assigned staff sees only assigned service tickets when listing without service_id.
        code, exam_list = self.client.get(
            "/api/tickets", headers=self.exam_staff_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in exam_list],
            [
                self.legacy_ticket.ticket_number,
                exam_t1["ticket_number"],
                exam_t2["ticket_number"],
            ],
        )

        # Assigned staff can view and operate on assigned service.
        code, _ = self.client.get(
            f"/api/tickets/{exam_t1['ticket_number']}",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 200)

        code, called = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(called["ticket_number"], self.legacy_ticket.ticket_number)

        code, completed = self.client.patch(
            f"/api/tickets/{self.legacy_ticket.ticket_number}/complete",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(completed["status"], "completed")

        code, cancelled = self.client.patch(
            f"/api/tickets/{exam_t2['ticket_number']}/cancel",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(cancelled["status"], "cancelled")

        # Staff cannot access unassigned service by query or path parameter tampering.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.finance_service.id},
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": 9999},
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.get(
            f"/api/tickets/{finance_t1['ticket_number']}",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.post(
            f"/api/services/{self.finance_service.id}/call-next",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.post(
            "/api/services/9999/call-next",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.patch(
            f"/api/tickets/{finance_t1['ticket_number']}/complete",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        code, _ = self.client.patch(
            f"/api/tickets/{finance_t1['ticket_number']}/cancel",
            headers=self.exam_staff_headers,
        )
        self.assertEqual(code, 403)

        # Unassigned staff sees empty queue list and cannot manage any service.
        code, empty_list = self.client.get(
            "/api/tickets", headers=self.unassigned_staff_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(empty_list, [])

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.unassigned_staff_headers,
        )
        self.assertEqual(code, 403)

    def test_admin_can_access_and_manage_all_services(self):
        _, exam_t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_a_headers,
        )
        _, finance_t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.finance_service.id},
            headers=self.student_b_headers,
        )

        # Admin sees all queues across services.
        code, all_waiting = self.client.get(
            "/api/tickets", headers=self.admin_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in all_waiting],
            [
                self.legacy_ticket.ticket_number,
                exam_t1["ticket_number"],
                finance_t1["ticket_number"],
            ],
        )

        # Admin can view any ticket including legacy ticket.
        code, _ = self.client.get(
            f"/api/tickets/{self.legacy_ticket.ticket_number}",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 200)

        # Admin can call next, complete, and cancel across all services.
        code, called_exam = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            called_exam["ticket_number"], self.legacy_ticket.ticket_number
        )

        code, _ = self.client.patch(
            f"/api/tickets/{self.legacy_ticket.ticket_number}/complete",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 200)

        code, called_fin = self.client.post(
            f"/api/services/{self.finance_service.id}/call-next",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(called_fin["ticket_number"], finance_t1["ticket_number"])

        code, _ = self.client.patch(
            f"/api/tickets/{exam_t1['ticket_number']}/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 200)

        # Admin still receives 404 for nonexistent services.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": 9999},
            headers=self.admin_headers,
        )
        self.assertEqual(code, 404)

        code, _ = self.client.post(
            "/api/services/9999/call-next",
            headers=self.admin_headers,
        )
        self.assertEqual(code, 404)


class AdminAssignmentRBACIntegrationTests(unittest.TestCase):
    """RBAC integration tests for staff service assignment management."""

    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-assign-rbac-jwt-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_assign_rbac.db")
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
            self.exam_service = Service(
                name="Examination Office",
                description="Exam enquiries",
                average_service_minutes=5,
                is_active=True,
            )
            self.finance_service = Service(
                name="Finance Office",
                description="Fee enquiries",
                average_service_minutes=7,
                is_active=True,
            )
            self.admin_user = User(
                email="admin@example.edu",
                full_name="System Admin",
                password_hash=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            self.staff_user = User(
                email="staff@example.edu",
                full_name="Queue Staff",
                password_hash=hash_password("StaffPassword123!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            db.add_all(
                [self.exam_service, self.finance_service, self.admin_user, self.staff_user]
            )
            db.commit()
            db.refresh(self.exam_service)
            db.refresh(self.finance_service)
            db.refresh(self.admin_user)
            db.refresh(self.staff_user)

        self.admin_token = create_access_token(
            user_id=self.admin_user.id, role=UserRole.ADMIN.value
        )
        self.staff_token = create_access_token(
            user_id=self.staff_user.id, role=UserRole.STAFF.value
        )

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = RBACASGITestClient(app)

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

    def test_assigning_staff_grants_service_access(self):
        # Staff starts with no assignments.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 403)

        # Admin assigns staff to exam service.
        code, created = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_user.id, "service_id": self.exam_service.id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 201)
        assignment_id = created["assignment_id"]

        # Staff can now access the assigned service.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 200)

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 404)  # No waiting tickets, but access granted

        # Removing the assignment revokes access.
        code, _ = self.client.delete(
            f"/api/admin/assignments/{assignment_id}",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 204)

        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 403)

    def test_staff_assignments_to_multiple_services(self):
        code1, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_user.id, "service_id": self.exam_service.id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code1, 201)

        code2, _ = self.client.post(
            "/api/admin/assignments",
            {"user_id": self.staff_user.id, "service_id": self.finance_service.id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code2, 201)

        # Staff can access both services.
        code, exam_list = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 200)

        code, finance_list = self.client.get(
            "/api/tickets",
            params={"service_id": self.finance_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 200)

        # Removing one assignment revokes only that service.
        code, _ = self.client.get(
            f"/api/admin/users/{self.staff_user.id}/assignments",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        # Remove exam assignment.
        with self.TestingSessionLocal() as db:
            assignment = db.scalar(
                select(StaffServiceAssignment).where(
                    StaffServiceAssignment.user_id == self.staff_user.id,
                    StaffServiceAssignment.service_id == self.exam_service.id,
                )
            )
            self.assertIsNotNone(assignment)
            exam_assignment_id = assignment.id

        code, _ = self.client.delete(
            f"/api/admin/assignments/{exam_assignment_id}",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 204)

        # Exam access revoked.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 403)

        # Finance access still works.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.finance_service.id},
            headers=self._staff_headers(),
        )
        self.assertEqual(code, 200)

    def test_administrator_retains_all_service_access_without_assignments(self):
        # Admin has no staff_service_assignments but can access all services.
        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": self.finance_service.id},
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 200)

        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)  # No tickets, but access granted

        code, _ = self.client.post(
            f"/api/services/{self.finance_service.id}/call-next",
            headers=self._admin_headers(),
        )
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
