from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import build_user_profile, get_current_user, require_roles
from app.models import User, UserRole
from app.schemas import UserProfileResponse, normalize_and_validate_email
from app.security import hash_password
from app.services.audit import (
    AUDIT_ACTION_ADMIN_ACTIVATED,
    AUDIT_ACTION_ADMIN_CREATED,
    AUDIT_ACTION_ADMIN_DEACTIVATED,
    AUDIT_ACTION_ADMIN_ROLE_CHANGED,
    log_action,
)

router = APIRouter()


# --- Request schemas ---


class CreateStaffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return stripped

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value


class ChangeRoleRequest(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        role = value.strip().lower()
        if role not in (UserRole.STUDENT.value, UserRole.STAFF.value):
            raise ValueError("Role must be 'student' or 'staff'.")
        return role


# --- Mutation helper ---


def _admin_503() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Service temporarily unavailable due to database lock contention.",
    )


# --- Endpoints ---


@router.get("/users", response_model=list[UserProfileResponse])
def list_users(
    search: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    statement = select(User).options(joinedload(User.service_assignments))

    if search:
        search_pattern = f"%{search.lower()}%"
        statement = statement.where(
            or_(
                func.lower(User.email).like(search_pattern),
                func.lower(User.full_name).like(search_pattern),
            )
        )

    if role:
        statement = statement.where(User.role == role)

    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))

    statement = statement.order_by(User.id.asc())

    result = db.execute(statement)
    users = result.unique().scalars().all()
    return [build_user_profile(user) for user in users]


@router.get("/users/{user_id}", response_model=UserProfileResponse)
def get_user(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User)
        .options(joinedload(User.service_assignments))
        .where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return build_user_profile(user)


@router.post(
    "/users",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_staff(
    request: CreateStaffRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    request_db: Session = Depends(get_db),
):
    email = request.email
    full_name = request.full_name.strip()
    password = request.password

    engine = request_db.get_bind()
    conn = engine.connect()
    try:
        conn.execute(text("BEGIN IMMEDIATE"))
        session = Session(
            bind=conn, join_transaction_mode="control_fully"
        )

        # Duplicate email check inside the lock.
        existing = session.scalar(select(User).where(User.email == email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role=UserRole.STAFF.value,
            is_active=True,
        )
        session.add(user)
        session.flush()

        log_action(
            session,
            AUDIT_ACTION_ADMIN_CREATED,
            actor_id=current_user.id,
            target_user_id=user.id,
            detail={"email": email, "role": UserRole.STAFF.value},
        )

        response = build_user_profile(user)
        session.commit()
        return response
    except IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    except OperationalError:
        conn.rollback()
        raise _admin_503()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )
    finally:
        conn.close()


@router.patch(
    "/users/{user_id}/activate",
    response_model=UserProfileResponse,
)
def activate_user(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    request_db: Session = Depends(get_db),
):
    engine = request_db.get_bind()
    conn = engine.connect()
    try:
        conn.execute(text("BEGIN IMMEDIATE"))
        session = Session(
            bind=conn, join_transaction_mode="control_fully"
        )

        target = session.scalar(
            select(User)
            .options(joinedload(User.service_assignments))
            .where(User.id == user_id)
        )
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        if target.is_active:
            response = build_user_profile(target)
            session.rollback()
            return response

        target.is_active = True
        log_action(
            session,
            AUDIT_ACTION_ADMIN_ACTIVATED,
            actor_id=current_user.id,
            target_user_id=target.id,
            detail={"email": target.email},
        )

        response = build_user_profile(target)
        session.commit()
        return response
    except OperationalError:
        conn.rollback()
        raise _admin_503()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )
    finally:
        conn.close()


@router.patch(
    "/users/{user_id}/deactivate",
    response_model=UserProfileResponse,
)
def deactivate_user(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    request_db: Session = Depends(get_db),
):
    # Self-protection check before acquiring the lock.
    if current_user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot deactivate your own account.",
        )

    engine = request_db.get_bind()
    conn = engine.connect()
    try:
        conn.execute(text("BEGIN IMMEDIATE"))
        session = Session(
            bind=conn, join_transaction_mode="control_fully"
        )

        target = session.scalar(
            select(User)
            .options(joinedload(User.service_assignments))
            .where(User.id == user_id)
        )
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        # Self-protection re-check inside the lock (defence in depth).
        if current_user.id == target.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot deactivate your own account.",
            )

        # Last-active-administrator protection inside the lock.
        if target.role == UserRole.ADMIN.value and target.is_active:
            active_admin_count = session.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.role == UserRole.ADMIN.value,
                    User.is_active.is_(True),
                )
            )
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot deactivate the last active administrator.",
                )

        if not target.is_active:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already inactive.",
            )

        target.is_active = False
        log_action(
            session,
            AUDIT_ACTION_ADMIN_DEACTIVATED,
            actor_id=current_user.id,
            target_user_id=target.id,
            detail={"email": target.email},
        )

        response = build_user_profile(target)
        session.commit()
        return response
    except OperationalError:
        conn.rollback()
        raise _admin_503()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )
    finally:
        conn.close()


@router.patch(
    "/users/{user_id}/role",
    response_model=UserProfileResponse,
)
def change_user_role(
    user_id: int,
    request: ChangeRoleRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    request_db: Session = Depends(get_db),
):
    # Self-protection check before acquiring the lock.
    if current_user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot change your own role.",
        )

    new_role = request.role

    engine = request_db.get_bind()
    conn = engine.connect()
    try:
        conn.execute(text("BEGIN IMMEDIATE"))
        session = Session(
            bind=conn, join_transaction_mode="control_fully"
        )

        target = session.scalar(
            select(User)
            .options(joinedload(User.service_assignments))
            .where(User.id == user_id)
        )
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        # Self-protection re-check inside the lock (defence in depth).
        if current_user.id == target.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot change your own role.",
            )

        # No state change.
        if target.role == new_role:
            response = build_user_profile(target)
            session.rollback()
            return response

        # Prevent demotion of the last active administrator.
        if (
            target.role == UserRole.ADMIN.value
            and new_role != UserRole.ADMIN.value
        ):
            active_admin_count = session.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.role == UserRole.ADMIN.value,
                    User.is_active.is_(True),
                )
            )
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot demote the last active administrator.",
                )

        previous_role = target.role
        target.role = new_role
        log_action(
            session,
            AUDIT_ACTION_ADMIN_ROLE_CHANGED,
            actor_id=current_user.id,
            target_user_id=target.id,
            detail={
                "email": target.email,
                "previous_role": previous_role,
                "new_role": new_role,
            },
        )

        response = build_user_profile(target)
        session.commit()
        return response
    except OperationalError:
        conn.rollback()
        raise _admin_503()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )
    finally:
        conn.close()
