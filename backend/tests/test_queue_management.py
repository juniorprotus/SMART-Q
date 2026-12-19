import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import anyio
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app, ensure_queue_indexes, transition_ticket_status  # noqa: E402
from app.models import (  # noqa: E402
    QueueTicket,
    Service,
    StaffServiceAssignment,
    TicketStatus,
    User,
    UserRole,
)
from app.security import create_access_token, hash_password  # noqa: E402


class ASGITestClient:
    """Lightweight in-process ASGI client backed by anyio."""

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

    def get(
        self,
        path: str,
        params: dict | None = None,
        headers: dict[str, str] | None = None,
    ):
        return self.request("GET", path, params=params, headers=headers)

    def post(
        self,
        path: str,
        json_body: dict | None = None,
        headers: dict[str, str] | None = None,
    ):
        return self.request("POST", path, json_body=json_body, headers=headers)

    def patch(
        self,
        path: str,
        json_body: dict | None = None,
        headers: dict[str, str] | None = None,
    ):
        return self.request("PATCH", path, json_body=json_body, headers=headers)


class StaffQueueManagementTests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-queue-regression-secret-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_smartq.db")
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
                description="Exam cards, results and examination enquiries",
                average_service_minutes=5,
                is_active=True,
            )
            self.finance_service = Service(
                name="Finance Office",
                description="Fee statements, payments and financial enquiries",
                average_service_minutes=7,
                is_active=True,
            )
            self.inactive_service = Service(
                name="Archived Desk",
                description="Inactive service for validation checks",
                average_service_minutes=10,
                is_active=False,
            )
            self.student_user = User(
                email="student.reg@example.edu",
                full_name="Regression Student",
                password_hash=hash_password("StudentPass123!"),
                role=UserRole.STUDENT.value,
                is_active=True,
            )
            self.staff_user = User(
                email="staff.reg@example.edu",
                full_name="Regression Staff",
                password_hash=hash_password("StaffPass123!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            db.add_all(
                [
                    self.exam_service,
                    self.finance_service,
                    self.inactive_service,
                    self.student_user,
                    self.staff_user,
                ]
            )
            db.flush()
            db.add_all(
                [
                    StaffServiceAssignment(
                        user_id=self.staff_user.id,
                        service_id=self.exam_service.id,
                    ),
                    StaffServiceAssignment(
                        user_id=self.staff_user.id,
                        service_id=self.finance_service.id,
                    ),
                    StaffServiceAssignment(
                        user_id=self.staff_user.id,
                        service_id=self.inactive_service.id,
                    ),
                ]
            )
            db.commit()
            db.refresh(self.exam_service)
            db.refresh(self.finance_service)
            db.refresh(self.inactive_service)
            db.refresh(self.student_user)
            db.refresh(self.staff_user)

        student_token = create_access_token(
            user_id=self.student_user.id,
            role=UserRole.STUDENT.value,
        )
        staff_token = create_access_token(
            user_id=self.staff_user.id,
            role=UserRole.STAFF.value,
        )
        self.student_headers = {"Authorization": f"Bearer {student_token}"}
        self.staff_headers = {"Authorization": f"Bearer {staff_token}"}

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = ASGITestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()
        if self._prev_secret is None:
            os.environ.pop("SECRET_KEY", None)
        else:
            os.environ["SECRET_KEY"] = self._prev_secret
        get_settings.cache_clear()

    def test_existing_student_and_health_endpoints_preserved(self):
        status_code, health = self.client.get("/api/health")
        self.assertEqual(status_code, 200)
        self.assertEqual(health["status"], "healthy")

        status_code, services = self.client.get("/api/services")
        self.assertEqual(status_code, 200)
        self.assertEqual(len(services), 2)
        self.assertEqual(
            [s["name"] for s in services],
            ["Examination Office", "Finance Office"],
        )

        status_code, created = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        self.assertEqual(status_code, 201)
        self.assertEqual(
            set(created.keys()),
            {
                "ticket_number",
                "service_name",
                "status",
                "queue_position",
                "estimated_wait_minutes",
                "created_at",
            },
        )
        self.assertEqual(created["status"], "waiting")
        self.assertEqual(created["queue_position"], 1)
        self.assertEqual(created["estimated_wait_minutes"], 0)

        status_code, fetched = self.client.get(
            f"/api/tickets/{created['ticket_number']}",
            headers=self.student_headers,
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(fetched, created)

        status_code, _ = self.client.post(
            "/api/tickets",
            {"service_id": self.inactive_service.id},
            headers=self.student_headers,
        )
        self.assertEqual(status_code, 404)

        status_code, _ = self.client.get(
            "/api/tickets/SQ-99-NOTFOUND",
            headers=self.student_headers,
        )
        self.assertEqual(status_code, 404)

    def test_list_tickets_filtering_and_fifo_order(self):
        base_time = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
        with self.TestingSessionLocal() as db:
            t_exam_1 = QueueTicket(
                ticket_number="SQ-01-AAA001",
                service_id=self.exam_service.id,
                status=TicketStatus.WAITING.value,
                created_at=base_time,
            )
            t_exam_2 = QueueTicket(
                ticket_number="SQ-01-AAA002",
                service_id=self.exam_service.id,
                status=TicketStatus.WAITING.value,
                created_at=base_time,
            )
            t_fin_1 = QueueTicket(
                ticket_number="SQ-02-BBB001",
                service_id=self.finance_service.id,
                status=TicketStatus.WAITING.value,
                created_at=base_time + timedelta(seconds=1),
            )
            t_done = QueueTicket(
                ticket_number="SQ-01-DONE01",
                service_id=self.exam_service.id,
                status=TicketStatus.COMPLETED.value,
                created_at=base_time - timedelta(minutes=5),
            )
            db.add_all([t_exam_1, t_exam_2, t_fin_1, t_done])
            db.commit()

        # Default lists waiting tickets in FIFO order (created_at, id).
        code, waiting_all = self.client.get(
            "/api/tickets", headers=self.staff_headers
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in waiting_all],
            ["SQ-01-AAA001", "SQ-01-AAA002", "SQ-02-BBB001"],
        )

        # Filter by service_id.
        code, exam_waiting = self.client.get(
            "/api/tickets",
            params={"service_id": self.exam_service.id},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(
            [t["ticket_number"] for t in exam_waiting],
            ["SQ-01-AAA001", "SQ-01-AAA002"],
        )

        # Filter by status=completed.
        code, completed = self.client.get(
            "/api/tickets",
            params={"status": "completed"},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual([t["ticket_number"] for t in completed], ["SQ-01-DONE01"])
        self.assertEqual(completed[0]["queue_position"], 0)
        self.assertEqual(completed[0]["estimated_wait_minutes"], 0)

        # Validate filters.
        code, _ = self.client.get(
            "/api/tickets",
            params={"status": "invalid"},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 422)

        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": 0},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 422)

        code, _ = self.client.get(
            "/api/tickets",
            params={"service_id": 9999},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 403)

    def test_fifo_call_next_and_strict_fifo_enforcement(self):
        base_time = datetime(2026, 12, 11, 11, 0, tzinfo=timezone.utc)
        with self.TestingSessionLocal() as db:
            t1 = QueueTicket(
                ticket_number="SQ-01-FIRST1",
                service_id=self.exam_service.id,
                status=TicketStatus.WAITING.value,
                created_at=base_time,
            )
            t2 = QueueTicket(
                ticket_number="SQ-01-SECOND",
                service_id=self.exam_service.id,
                status=TicketStatus.WAITING.value,
                created_at=base_time,
            )
            db.add_all([t1, t2])
            db.commit()

        # No manual arbitrary serve endpoint exists.
        code, _ = self.client.patch(
            "/api/tickets/SQ-01-SECOND/serve", headers=self.staff_headers
        )
        self.assertIn(code, (404, 405))

        # Call next picks earliest ticket by (created_at, id).
        code, called = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(called["ticket_number"], "SQ-01-FIRST1")
        self.assertEqual(called["status"], "serving")
        self.assertEqual(called["queue_position"], 1)
        self.assertEqual(called["estimated_wait_minutes"], 0)

        # Calling next again while SQ-01-FIRST1 is serving returns 409.
        code, _ = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)

        # Calling next for empty queue or inactive service returns 404.
        code, _ = self.client.post(
            f"/api/services/{self.finance_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 404)

        code, _ = self.client.post(
            f"/api/services/{self.inactive_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 404)

        code, _ = self.client.post(
            "/api/services/9999/call-next", headers=self.staff_headers
        )
        self.assertEqual(code, 403)

    def test_complete_cancel_and_invalid_transitions(self):
        _, t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        _, t2 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )

        # Cannot complete a waiting ticket.
        code, _ = self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/complete",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)

        # Call t1 -> serving.
        code, serving_t1 = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(serving_t1["ticket_number"], t1["ticket_number"])

        # Cannot cancel a serving ticket.
        code, _ = self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/cancel",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)

        # Complete serving ticket.
        code, completed_t1 = self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/complete",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(completed_t1["status"], "completed")
        self.assertEqual(completed_t1["queue_position"], 0)
        self.assertEqual(completed_t1["estimated_wait_minutes"], 0)

        # Cannot complete or cancel an already completed ticket.
        code, _ = self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/complete",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)
        code, _ = self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/cancel",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)

        # Cancel waiting ticket t2.
        code, cancelled_t2 = self.client.patch(
            f"/api/tickets/{t2['ticket_number']}/cancel",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(cancelled_t2["status"], "cancelled")
        self.assertEqual(cancelled_t2["queue_position"], 0)
        self.assertEqual(cancelled_t2["estimated_wait_minutes"], 0)

        # Cannot cancel or complete a cancelled ticket.
        code, _ = self.client.patch(
            f"/api/tickets/{t2['ticket_number']}/cancel",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)
        code, _ = self.client.patch(
            f"/api/tickets/{t2['ticket_number']}/complete",
            headers=self.staff_headers,
        )
        self.assertEqual(code, 409)

        # Missing ticket returns 404.
        code, _ = self.client.patch(
            "/api/tickets/SQ-01-MISSING/complete", headers=self.staff_headers
        )
        self.assertEqual(code, 404)
        code, _ = self.client.patch(
            "/api/tickets/SQ-01-MISSING/cancel", headers=self.staff_headers
        )
        self.assertEqual(code, 404)

    def test_multiple_services_can_serve_concurrently(self):
        _, exam_ticket = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        _, finance_ticket = self.client.post(
            "/api/tickets",
            {"service_id": self.finance_service.id},
            headers=self.student_headers,
        )

        code1, res1 = self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.staff_headers,
        )
        code2, res2 = self.client.post(
            f"/api/services/{self.finance_service.id}/call-next",
            headers=self.staff_headers,
        )
        self.assertEqual(code1, 200)
        self.assertEqual(code2, 200)
        self.assertEqual(res1["ticket_number"], exam_ticket["ticket_number"])
        self.assertEqual(res2["ticket_number"], finance_ticket["ticket_number"])

        code, serving_all = self.client.get(
            "/api/tickets",
            params={"status": "serving"},
            headers=self.staff_headers,
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(serving_all), 2)

    def test_partial_unique_index_prevents_multiple_serving_and_rolls_back(self):
        with self.TestingSessionLocal() as db:
            t1 = QueueTicket(
                ticket_number="SQ-01-IDX001",
                service_id=self.exam_service.id,
                status=TicketStatus.SERVING.value,
            )
            t2 = QueueTicket(
                ticket_number="SQ-01-IDX002",
                service_id=self.exam_service.id,
                status=TicketStatus.SERVING.value,
            )
            db.add(t1)
            db.commit()

            db.add(t2)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Ensure transition_ticket_status also rolls back on IntegrityError.
            t_wait = QueueTicket(
                ticket_number="SQ-01-WAIT03",
                service_id=self.exam_service.id,
                status=TicketStatus.WAITING.value,
            )
            db.add(t_wait)
            db.commit()
            db.refresh(t_wait)

            with patch.object(
                db,
                "commit",
                side_effect=IntegrityError("mock", {}, Exception("unique")),
            ):
                with self.assertRaises(Exception) as ctx:
                    transition_ticket_status(t_wait, TicketStatus.SERVING, db)
                self.assertEqual(getattr(ctx.exception, "status_code", None), 409)

            # Verify session remains usable and t_wait stayed waiting after rollback.
            reloaded = db.scalar(
                select(QueueTicket).where(
                    QueueTicket.ticket_number == "SQ-01-WAIT03"
                )
            )
            self.assertEqual(reloaded.status, TicketStatus.WAITING.value)

    def test_ensure_queue_indexes_safe_on_existing_database(self):
        temp_dir = tempfile.TemporaryDirectory()
        try:
            legacy_db = os.path.join(temp_dir.name, "legacy.db")
            legacy_engine = create_engine(
                f"sqlite:///{legacy_db}",
                connect_args={"check_same_thread": False},
            )
            with legacy_engine.begin() as conn:
                conn.exec_driver_sql(
                    """
                    CREATE TABLE services (
                        id INTEGER PRIMARY KEY,
                        name VARCHAR(100) UNIQUE NOT NULL,
                        description VARCHAR(255) NOT NULL,
                        average_service_minutes INTEGER NOT NULL,
                        is_active BOOLEAN NOT NULL
                    );
                    """
                )
                conn.exec_driver_sql(
                    """
                    CREATE TABLE queue_tickets (
                        id INTEGER PRIMARY KEY,
                        ticket_number VARCHAR(30) UNIQUE NOT NULL,
                        service_id INTEGER NOT NULL,
                        status VARCHAR(20) NOT NULL,
                        created_at DATETIME NOT NULL
                    );
                    """
                )
                conn.exec_driver_sql(
                    "INSERT INTO services VALUES (1, 'Exam', 'Desc', 5, 1);"
                )
                conn.exec_driver_sql(
                    "INSERT INTO queue_tickets VALUES (1, 'SQ-01-OLD001', 1, 'waiting', '2026-12-11T10:00:00+00:00');"
                )

            ensure_queue_indexes(legacy_engine)
            ensure_queue_indexes(legacy_engine)  # Idempotent second run.

            with legacy_engine.begin() as conn:
                row = conn.exec_driver_sql(
                    "SELECT ticket_number, status FROM queue_tickets WHERE id = 1"
                ).fetchone()
                self.assertEqual(row, ("SQ-01-OLD001", "waiting"))
            legacy_engine.dispose()
        finally:
            temp_dir.cleanup()

    def test_queue_position_and_wait_recalculation_and_isolation(self):
        # Create 3 tickets for Exam Office (5 min avg) and 1 for Finance Office (7 min avg).
        _, t1 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        _, t2 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        _, t3 = self.client.post(
            "/api/tickets",
            {"service_id": self.exam_service.id},
            headers=self.student_headers,
        )
        _, f1 = self.client.post(
            "/api/tickets",
            {"service_id": self.finance_service.id},
            headers=self.student_headers,
        )

        self.assertEqual((t1["queue_position"], t1["estimated_wait_minutes"]), (1, 0))
        self.assertEqual((t2["queue_position"], t2["estimated_wait_minutes"]), (2, 5))
        self.assertEqual((t3["queue_position"], t3["estimated_wait_minutes"]), (3, 10))
        self.assertEqual((f1["queue_position"], f1["estimated_wait_minutes"]), (1, 0))

        # Call next on Exam Office: t1 -> serving; t2, t3 remain behind serving ticket.
        self.client.post(
            f"/api/services/{self.exam_service.id}/call-next",
            headers=self.staff_headers,
        )
        _, t1_now = self.client.get(
            f"/api/tickets/{t1['ticket_number']}", headers=self.student_headers
        )
        _, t2_now = self.client.get(
            f"/api/tickets/{t2['ticket_number']}", headers=self.student_headers
        )
        _, t3_now = self.client.get(
            f"/api/tickets/{t3['ticket_number']}", headers=self.student_headers
        )
        self.assertEqual((t1_now["queue_position"], t1_now["estimated_wait_minutes"]), (1, 0))
        self.assertEqual((t2_now["queue_position"], t2_now["estimated_wait_minutes"]), (2, 5))
        self.assertEqual((t3_now["queue_position"], t3_now["estimated_wait_minutes"]), (3, 10))

        # Cancel t2 -> t3 moves up behind t1.
        self.client.patch(
            f"/api/tickets/{t2['ticket_number']}/cancel",
            headers=self.staff_headers,
        )
        _, t2_now = self.client.get(
            f"/api/tickets/{t2['ticket_number']}", headers=self.student_headers
        )
        _, t3_now = self.client.get(
            f"/api/tickets/{t3['ticket_number']}", headers=self.student_headers
        )
        self.assertEqual((t2_now["queue_position"], t2_now["estimated_wait_minutes"]), (0, 0))
        self.assertEqual((t3_now["queue_position"], t3_now["estimated_wait_minutes"]), (2, 5))

        # Complete t1 -> t3 moves to position 1, wait 0.
        self.client.patch(
            f"/api/tickets/{t1['ticket_number']}/complete",
            headers=self.staff_headers,
        )
        _, t1_now = self.client.get(
            f"/api/tickets/{t1['ticket_number']}", headers=self.student_headers
        )
        _, t3_now = self.client.get(
            f"/api/tickets/{t3['ticket_number']}", headers=self.student_headers
        )
        self.assertEqual((t1_now["queue_position"], t1_now["estimated_wait_minutes"]), (0, 0))
        self.assertEqual((t3_now["queue_position"], t3_now["estimated_wait_minutes"]), (1, 0))

        # Finance queue remained completely isolated.
        _, f1_now = self.client.get(
            f"/api/tickets/{f1['ticket_number']}", headers=self.student_headers
        )
        self.assertEqual((f1_now["queue_position"], f1_now["estimated_wait_minutes"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
