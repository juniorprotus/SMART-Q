from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.database import get_db
from app.dependencies import build_user_profile, get_current_user, require_roles
from app.models import Service, StaffServiceAssignment, User, UserRole
from app.schemas import (
    AdminServiceResponse,
    ServiceAssignmentSummary,
    ServiceCreateRequest,
    ServiceStatusUpdateRequest,
    ServiceUpdateRequest,
    UserProfileResponse,
    normalize_and_validate_email,
)
from app.security import hash_password
from app.services.audit import (
    AUDIT_ACTION_ADMIN_ACTIVATED,
    AUDIT_ACTION_ADMIN_CREATED,
    AUDIT_ACTION_ADMIN_DEACTIVATED,
    AUDIT_ACTION_ADMIN_ROLE_CHANGED,
    AUDIT_ACTION_SERVICE_ACTIVATE,
    AUDIT_ACTION_SERVICE_CREATE,
    AUDIT_ACTION_SERVICE_DEACTIVATE,
    AUDIT_ACTION_SERVICE_UPDATE,
    AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE,
    AUDIT_ACTION_STAFF_ASSIGNMENT_DELETE,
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


class AssignStaffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(gt=0)
    service_id: int = Field(gt=0)


class StaffAssignmentResponse(BaseModel):
    assignment_id: int
    user_id: int
    service_id: int
    service_name: str
    service_is_active: bool


# --- Mutation helper ---


def _admin_503() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Service temporarily unavailable due to database lock contention.",
    )


def _load_service_assignments(
    session: Session, service_id: int
) -> list[StaffServiceAssignment]:
    return list(
        session.scalars(
            select(StaffServiceAssignment)
            .options(joinedload(StaffServiceAssignment.user))
            .where(StaffServiceAssignment.service_id == service_id)
            .order_by(StaffServiceAssignment.id.asc())
        ).all()
    )


def _build_admin_service(
    service: Service, assignments: list[StaffServiceAssignment]
) -> AdminServiceResponse:
    return AdminServiceResponse(
        id=service.id,
        name=service.name,
        description=service.description,
        average_service_minutes=service.average_service_minutes,
        is_active=service.is_active,
        assignments=[
            ServiceAssignmentSummary(
                assignment_id=assignment.id,
                user_id=assignment.user.id,
                email=assignment.user.email,
                full_name=assignment.user.full_name,
                role=assignment.user.role,
            )
            for assignment in assignments
        ],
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


@router.get(
    "/users/{user_id}/assignments",
    response_model=list[StaffAssignmentResponse],
)
def list_staff_assignments(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    request_db: Session = Depends(get_db),
):
    target = request_db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if target.role != UserRole.STAFF.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assignments can only be managed for staff members.",
        )

    statement = (
        select(StaffServiceAssignment, Service)
        .join(Service, StaffServiceAssignment.service_id == Service.id)
        .where(StaffServiceAssignment.user_id == user_id)
        .order_by(Service.name.asc())
    )
    results = request_db.execute(statement).all()
    return [
        StaffAssignmentResponse(
            assignment_id=assignment.id,
            user_id=assignment.user_id,
            service_id=assignment.service_id,
            service_name=service.name,
            service_is_active=service.is_active,
        )
        for assignment, service in results
    ]


@router.post(
    "/assignments",
    response_model=StaffAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_staff_to_service(
    request: AssignStaffRequest,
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

        # Validate target user.
        target = session.scalar(select(User).where(User.id == request.user_id))
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        if target.role != UserRole.STAFF.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only staff members can be assigned to services.",
            )
        if not target.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot assign an inactive staff member.",
            )

        # Validate service.
        service = session.scalar(
            select(Service).where(Service.id == request.service_id)
        )
        if service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found.",
            )
        if not service.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot assign staff to an inactive service.",
            )

        # Check for duplicate assignment.
        existing = session.scalar(
            select(StaffServiceAssignment).where(
                StaffServiceAssignment.user_id == request.user_id,
                StaffServiceAssignment.service_id == request.service_id,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This staff member is already assigned to this service.",
            )

        assignment = StaffServiceAssignment(
            user_id=request.user_id,
            service_id=request.service_id,
        )
        session.add(assignment)
        session.flush()

        log_action(
            session,
            AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE,
            actor_id=current_user.id,
            target_user_id=target.id,
            detail={
                "user_id": target.id,
                "service_id": service.id,
                "service_name": service.name,
            },
        )

        response = StaffAssignmentResponse(
            assignment_id=assignment.id,
            user_id=assignment.user_id,
            service_id=assignment.service_id,
            service_name=service.name,
            service_is_active=service.is_active,
        )
        session.commit()
        return response
    except IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This staff member is already assigned to this service.",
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


@router.delete(
    "/assignments/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_staff_assignment(
    assignment_id: int,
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

        assignment = session.scalar(
            select(StaffServiceAssignment).where(
                StaffServiceAssignment.id == assignment_id
            )
        )
        if assignment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found.",
            )

        user_id = assignment.user_id
        service_id = assignment.service_id
        service_name = assignment.service.name

        session.delete(assignment)

        log_action(
            session,
            AUDIT_ACTION_STAFF_ASSIGNMENT_DELETE,
            actor_id=current_user.id,
            target_user_id=user_id,
            detail={
                "user_id": user_id,
                "service_id": service_id,
                "service_name": service_name,
            },
        )

        session.commit()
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


@router.get("/services", response_model=list[AdminServiceResponse])
def list_services(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    services = db.scalars(
        select(Service)
        .options(
            selectinload(Service.staff_assignments).joinedload(
                StaffServiceAssignment.user
            )
        )
        .order_by(Service.id.asc())
    ).all()
    return [_build_admin_service(service, service.staff_assignments) for service in services]


@router.post(
    "/services",
    response_model=AdminServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_service(
    request: ServiceCreateRequest,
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

        # Case-insensitive duplicate check inside the lock.
        existing = session.scalar(
            select(Service).where(func.lower(Service.name) == func.lower(request.name))
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A service with this name already exists.",
            )

        service = Service(
            name=request.name,
            description=request.description,
            average_service_minutes=request.average_service_minutes,
            is_active=True,
        )
        session.add(service)
        session.flush()

        log_action(
            session,
            AUDIT_ACTION_SERVICE_CREATE,
            actor_id=current_user.id,
            target_user_id=None,
            detail={"service_id": service.id, "name": service.name},
        )

        response = _build_admin_service(service, [])
        session.commit()
        return response
    except IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this name already exists.",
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


@router.patch("/services/{service_id}", response_model=AdminServiceResponse)
def update_service(
    service_id: int,
    request: ServiceUpdateRequest,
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

        service = session.scalar(
            select(Service).where(Service.id == service_id)
        )
        if service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found.",
            )

        changes: dict = {}

        if request.name is not None:
            existing = session.scalar(
                select(Service).where(
                    func.lower(Service.name) == func.lower(request.name),
                    Service.id != service_id,
                )
            )
            if existing is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A service with this name already exists.",
                )
            service.name = request.name
            changes["name"] = request.name

        if request.description is not None:
            service.description = request.description
            changes["description"] = request.description

        if request.average_service_minutes is not None:
            service.average_service_minutes = request.average_service_minutes
            changes["average_service_minutes"] = request.average_service_minutes

        log_action(
            session,
            AUDIT_ACTION_SERVICE_UPDATE,
            actor_id=current_user.id,
            target_user_id=None,
            detail={"service_id": service.id, "changes": changes},
        )

        assignments = _load_service_assignments(session, service_id)
        response = _build_admin_service(service, assignments)
        session.commit()
        return response
    except IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this name already exists.",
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


@router.patch("/services/{service_id}/status", response_model=AdminServiceResponse)
def set_service_status(
    service_id: int,
    request: ServiceStatusUpdateRequest,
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

        service = session.scalar(
            select(Service).where(Service.id == service_id)
        )
        if service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found.",
            )

        service.is_active = request.is_active

        log_action(
            session,
            AUDIT_ACTION_SERVICE_ACTIVATE
            if request.is_active
            else AUDIT_ACTION_SERVICE_DEACTIVATE,
            actor_id=current_user.id,
            target_user_id=None,
            detail={
                "service_id": service.id,
                "name": service.name,
                "is_active": request.is_active,
            },
        )

        assignments = _load_service_assignments(session, service_id)
        response = _build_admin_service(service, assignments)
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
