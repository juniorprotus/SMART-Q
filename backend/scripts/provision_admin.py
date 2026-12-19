"""Initial administrator provisioning script for SMART-Q.

Run from the project root:

    python backend/scripts/provision_admin.py

The script prompts interactively for administrator email, full name, and
password (via getpass), hashes the password with Argon2, creates a single
ADMIN account, and records an ``admin.provisioned`` audit entry in the same
transaction.  It refuses to run if any administrator account already exists.
No public API endpoint is created for this operation.
"""

import getpass
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

DB_PATH = BACKEND_DIR / "smartq.db"

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

from app.models import User, UserRole  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.audit import (  # noqa: E402
    AUDIT_ACTION_ADMIN_PROVISIONED,
    log_action,
)


def _prompt_email() -> str:
    """Prompt for a non-empty administrator email."""
    while True:
        email = input("Administrator email: ").strip().lower()
        if email:
            return email
        print("Email is required.")


def _prompt_full_name() -> str:
    """Prompt for a non-empty administrator full name."""
    while True:
        name = input("Administrator full name: ").strip()
        if name:
            return name
        print("Full name is required.")


def _prompt_password() -> str:
    """Prompt for a password and confirmation, returning on match."""
    while True:
        password = getpass.getpass("Administrator password: ")
        confirmation = getpass.getpass("Confirm administrator password: ")
        if not password:
            print("Password is required.")
            continue
        if password != confirmation:
            print("Passwords do not match. Try again.")
            continue
        return password


def provision_admin(
    db: Session,
    email: str,
    full_name: str,
    password: str,
) -> int:
    """Provision an initial administrator account.

    Validates inputs, refuses if any administrator already exists (active or
    inactive), hashes the password with Argon2, creates the ADMIN account, and
    records an ``admin.provisioned`` audit entry.  The user record and audit
    entry are committed in a single transaction; if either operation fails,
    both are rolled back.

    Returns 0 on success, non-zero on failure.
    """
    # Validate required fields.
    if not email or not email.strip():
        print("Email is required.")
        return 1
    email = email.strip().lower()

    if not full_name or not full_name.strip():
        print("Full name is required.")
        return 1
    full_name = full_name.strip()

    if not password:
        print("Password is required.")
        return 1

    # Refuse if any administrator already exists (active or inactive).
    existing_admin = (
        db.query(User)
        .filter(User.role == UserRole.ADMIN.value)
        .first()
    )
    if existing_admin is not None:
        print("An administrator account already exists. Provisioning aborted.")
        return 1

    # Refuse if the email is already taken by any account.
    existing_email = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )
    if existing_email is not None:
        print("An account with this email already exists. Provisioning aborted.")
        return 1

    # Create the administrator account.
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    db.add(user)
    db.flush()  # Assign user.id without committing.

    # Record the audit entry in the same transaction.
    log_action(
        db,
        AUDIT_ACTION_ADMIN_PROVISIONED,
        actor_id=None,
        target_user_id=user.id,
        detail={"email": email},
    )

    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise

    print(f"Administrator account created: {user.email}")
    return 0


def _interactive_provision(db: Session) -> int:
    """Prompt interactively and delegate to provision_admin()."""
    email = _prompt_email()
    full_name = _prompt_full_name()
    password = _prompt_password()
    return provision_admin(db, email, full_name, password)


def main() -> None:
    db = SessionLocal()
    try:
        code = _interactive_provision(db)
    finally:
        db.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
