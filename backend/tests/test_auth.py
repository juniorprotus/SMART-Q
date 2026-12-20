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
    Service,
    StaffServiceAssignment,
    User,
    UserRole,
)
from app.security import (  # noqa: E402
    create_access_token,
    decode_access_token,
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


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self._prev_secret = os.environ.get("SECRET_KEY")
        os.environ["SECRET_KEY"] = "test-only-jwt-signing-secret-key-2026"
        get_settings.cache_clear()

        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_auth.db")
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

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = AuthASGITestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()
        if self._prev_secret is None:
            os.environ.pop("SECRET_KEY", None)
        else:
            os.environ["SECRET_KEY"] = self._prev_secret
        get_settings.cache_clear()

    def test_student_registration_and_password_hashing(self):
        code, created = self.client.post(
            "/api/auth/register",
            {
                "email": "  Student.One@Example.EDU ",
                "full_name": "Student One",
                "password": "StrongPassword123!",
                "university_id": "STD-001",
            },
        )
        self.assertEqual(code, 201)
        self.assertEqual(created["email"], "student.one@example.edu")
        self.assertEqual(created["full_name"], "Student One")
        self.assertEqual(created["role"], UserRole.STUDENT.value)
        self.assertEqual(created["assigned_service_ids"], [])
        self.assertNotIn("password_hash", created)
        self.assertNotIn("password", created)

        with self.TestingSessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == "student.one@example.edu")
            )
            self.assertIsNotNone(user)
            self.assertNotEqual(user.password_hash, "StrongPassword123!")
            self.assertTrue(user.password_hash.startswith("$argon2"))
            self.assertTrue(
                verify_password("StrongPassword123!", user.password_hash)
            )
            self.assertFalse(
                verify_password("WrongPassword!", user.password_hash)
            )

    def test_duplicate_email_rejected(self):
        payload = {
            "email": "dup@example.edu",
            "full_name": "First Student",
            "password": "StrongPassword123!",
        }
        code1, _ = self.client.post("/api/auth/register", payload)
        self.assertEqual(code1, 201)

        code2, body2 = self.client.post(
            "/api/auth/register",
            {
                "email": "DUP@EXAMPLE.EDU",
                "full_name": "Second Student",
                "password": "AnotherPassword123!",
            },
        )
        self.assertEqual(code2, 409)
        self.assertIn("email", body2["detail"].lower())

    def test_duplicate_university_id_rejected(self):
        payload1 = {
            "email": "student.one@example.edu",
            "full_name": "First Student",
            "password": "StrongPassword123!",
            "university_id": "STD-DUP-001",
        }
        code1, _ = self.client.post("/api/auth/register", payload1)
        self.assertEqual(code1, 201)

        code2, body2 = self.client.post(
            "/api/auth/register",
            {
                "email": "student.two@example.edu",
                "full_name": "Second Student",
                "password": "AnotherPassword123!",
                "university_id": "STD-DUP-001",
            },
        )
        self.assertEqual(code2, 409)
        self.assertIn("university id", body2["detail"].lower())

    def test_student_registration_cannot_create_staff_or_admin(self):
        for attempted_role in ("staff", "admin"):
            email = f"escalate.{attempted_role}@example.edu"
            code, body = self.client.post(
                "/api/auth/register",
                {
                    "email": email,
                    "full_name": "Attempted Escalation",
                    "password": "StrongPassword123!",
                    "role": attempted_role,
                },
            )
            self.assertEqual(code, 201)
            self.assertEqual(body["role"], UserRole.STUDENT.value)

            with self.TestingSessionLocal() as db:
                stored = db.scalar(select(User).where(User.email == email))
                self.assertIsNotNone(stored)
                self.assertEqual(stored.role, UserRole.STUDENT.value)

    def test_login_and_get_me_with_valid_jwt(self):
        self.client.post(
            "/api/auth/register",
            {
                "email": "jane@example.edu",
                "full_name": "Jane Student",
                "password": "StrongPassword123!",
            },
        )

        code, login_data = self.client.post(
            "/api/auth/login",
            {
                "email": "JANE@EXAMPLE.EDU",
                "password": "StrongPassword123!",
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(login_data["token_type"], "bearer")
        self.assertTrue(login_data["access_token"])
        self.assertEqual(login_data["user"]["role"], UserRole.STUDENT.value)
        self.assertEqual(login_data["user"]["assigned_service_ids"], [])
        self.assertNotIn("password_hash", login_data["user"])

        claims = decode_access_token(login_data["access_token"])
        self.assertEqual(claims["sub"], str(login_data["user"]["id"]))
        self.assertEqual(claims["role"], UserRole.STUDENT.value)
        self.assertIn("iat", claims)
        self.assertIn("exp", claims)

        me_code, me_data = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {login_data['access_token']}"},
        )
        self.assertEqual(me_code, 200)
        self.assertEqual(me_data, login_data["user"])

    def test_staff_profile_includes_assigned_service_ids(self):
        with self.TestingSessionLocal() as db:
            s1 = Service(
                name="Examination Office",
                description="Exam enquiries",
                average_service_minutes=5,
            )
            s2 = Service(
                name="Finance Office",
                description="Fee enquiries",
                average_service_minutes=7,
            )
            staff = User(
                email="staff@example.edu",
                full_name="Queue Staff",
                password_hash=hash_password("StaffPassword123!"),
                role=UserRole.STAFF.value,
                is_active=True,
            )
            db.add_all([s1, s2, staff])
            db.flush()
            db.add(
                StaffServiceAssignment(user_id=staff.id, service_id=s2.id)
            )
            db.commit()
            expected_service_id = s2.id

        code, login_data = self.client.post(
            "/api/auth/login",
            {"email": "staff@example.edu", "password": "StaffPassword123!"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(login_data["user"]["role"], UserRole.STAFF.value)
        self.assertEqual(
            login_data["user"]["assigned_service_ids"], [expected_service_id]
        )

    def test_invalid_credentials_do_not_reveal_email_existence(self):
        self.client.post(
            "/api/auth/register",
            {
                "email": "existing@example.edu",
                "full_name": "Existing User",
                "password": "StrongPassword123!",
            },
        )

        code_wrong_pw, body_wrong_pw = self.client.post(
            "/api/auth/login",
            {"email": "existing@example.edu", "password": "WrongPassword!"},
        )
        code_missing_email, body_missing_email = self.client.post(
            "/api/auth/login",
            {"email": "nonexistent@example.edu", "password": "WrongPassword!"},
        )
        self.assertEqual(code_wrong_pw, 401)
        self.assertEqual(code_missing_email, 401)
        self.assertEqual(body_wrong_pw["detail"], body_missing_email["detail"])

    def test_inactive_account_rejected_on_login_and_me(self):
        with self.TestingSessionLocal() as db:
            user = User(
                email="inactive@example.edu",
                full_name="Inactive User",
                password_hash=hash_password("StrongPassword123!"),
                role=UserRole.STUDENT.value,
                is_active=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            user_id = user.id

        login_code, _ = self.client.post(
            "/api/auth/login",
            {
                "email": "inactive@example.edu",
                "password": "StrongPassword123!",
            },
        )
        self.assertEqual(login_code, 403)

        token = create_access_token(
            user_id=user_id, role=UserRole.STUDENT.value
        )
        me_code, _ = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(me_code, 401)

    def test_invalid_and_expired_tokens_rejected(self):
        self.client.post(
            "/api/auth/register",
            {
                "email": "tokenuser@example.edu",
                "full_name": "Token User",
                "password": "StrongPassword123!",
            },
        )
        with self.TestingSessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == "tokenuser@example.edu")
            )
            user_id = user.id

        # Missing header
        code_missing, _ = self.client.get("/api/auth/me")
        self.assertEqual(code_missing, 401)

        # Malformed token
        code_bad, _ = self.client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        )
        self.assertEqual(code_bad, 401)

        # Expired token
        expired_token = create_access_token(
            user_id=user_id,
            role=UserRole.STUDENT.value,
            expires_delta=timedelta(minutes=-5),
        )
        code_expired, _ = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        self.assertEqual(code_expired, 401)


if __name__ == "__main__":
    unittest.main()
