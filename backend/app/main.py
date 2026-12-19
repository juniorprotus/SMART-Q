
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import Base, SessionLocal, engine, get_db
from app.models import (
    ALLOWED_TICKET_TRANSITIONS,
    QueueTicket,
    Service,
    TicketStatus,
    User,
    UserRole,
)
from app.schemas import (
    AuthTokenResponse,
    ServiceResponse,
    StaffTicketResponse,
    TicketCreate,
    TicketResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
)
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def ensure_queue_indexes(target_engine: Engine) -> None:
    """Create partial unique index safely for existing SQLite databases."""
    with target_engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_queue_tickets_one_serving_per_service "
                "ON queue_tickets (service_id) "
                "WHERE status = 'serving'"
            )
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create database tables and ensure new indexes exist on existing DBs.
    Base.metadata.create_all(bind=engine)
    ensure_queue_indexes(engine)

    # Add the initial university services if the database is empty.
    with SessionLocal() as db:
        existing_services = db.scalar(
            select(func.count()).select_from(Service)
        )

        if existing_services == 0:
            initial_services = [
                Service(
                    name="Examination Office",
                    description="Exam cards, results and examination enquiries",
                    average_service_minutes=5,
                ),
                Service(
                    name="Finance Office",
                    description="Fee statements, payments and financial enquiries",
                    average_service_minutes=7,
                ),
                Service(
                    name="Academic Registry",
                    description="Registration, course information and academic records",
                    average_service_minutes=4,
                ),
                Service(
                    name="ICT Support",
                    description="Student portals, accounts and technical assistance",
                    average_service_minutes=5,
                ),
            ]

            db.add_all(initial_services)
            db.commit()

    yield


app = FastAPI(
    title="SMART-Q API",
    description="Intelligent University Queue Management System",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "Welcome to SMART-Q API",
        "application": "SMART-Q",
        "version": "0.2.0",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "application": "SMART-Q",
        "message": "Backend is operational",
    }


@app.get("/api/services", response_model=list[ServiceResponse])
def get_services(db: Session = Depends(get_db)):
    statement = select(Service).where(Service.is_active.is_(True))
    return db.scalars(statement.order_by(Service.id)).all()


bearer_scheme = HTTPBearer(auto_error=False)


def build_user_profile(user: User) -> UserProfileResponse:
    assigned_service_ids = (
        sorted(
            assignment.service_id for assignment in user.service_assignments
        )
        if user.role == UserRole.STAFF.value
        else []
    )
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        assigned_service_ids=assigned_service_ids,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    auth_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise auth_error

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise auth_error

    user = db.scalar(
        select(User)
        .options(joinedload(User.service_assignments))
        .where(User.id == user_id)
    )
    if user is None or not user.is_active:
        raise auth_error

    return user


def require_roles(*allowed_roles: UserRole):
    """Dependency enforcing that the DB user holds one of allowed_roles."""
    allowed_values = {role.value for role in allowed_roles}

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return dependency


def ensure_service_access(user: User, service_id: int) -> None:
    """Verify staff assignment to service_id; admins can access all services."""
    if user.role == UserRole.ADMIN.value:
        return

    if user.role == UserRole.STAFF.value:
        assigned_service_ids = {
            assignment.service_id for assignment in user.service_assignments
        }
        if service_id in assigned_service_ids:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to manage this service.",
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this service.",
    )


def require_service_access(
    service_id: int,
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
) -> User:
    """Route dependency verifying staff assignment or admin role for service_id."""
    ensure_service_access(current_user, service_id)
    return current_user


@app.post(
    "/api/auth/register",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_student(
    request: UserRegisterRequest,
    db: Session = Depends(get_db),
):
    existing_email = db.scalar(
        select(User.id).where(User.email == request.email)
    )
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    if request.university_id is not None:
        existing_university_id = db.scalar(
            select(User.id).where(User.university_id == request.university_id)
        )
        if existing_university_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this university ID already exists.",
            )

    user = User(
        email=request.email,
        full_name=request.full_name,
        university_id=request.university_id,
        password_hash=hash_password(request.password),
        role=UserRole.STUDENT.value,
        is_active=True,
    )

    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with these details already exists.",
        )

    db.refresh(user)
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        assigned_service_ids=[],
    )


@app.post("/api/auth/login", response_model=AuthTokenResponse)
def login(
    request: UserLoginRequest,
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User)
        .options(joinedload(User.service_assignments))
        .where(User.email == request.email)
    )

    if user is None or not verify_password(
        request.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    access_token = create_access_token(user_id=user.id, role=user.role)
    return AuthTokenResponse(
        access_token=access_token,
        user=build_user_profile(user),
    )


@app.get("/api/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return build_user_profile(current_user)


def calculate_queue_metrics(
    ticket: QueueTicket,
    db: Session,
) -> tuple[int, int]:
    """Compute service-isolated queue position and estimated wait time."""
    if ticket.status == TicketStatus.SERVING.value:
        return 1, 0

    if ticket.status != TicketStatus.WAITING.value:
        return 0, 0

    serving_count = (
        db.scalar(
            select(func.count())
            .select_from(QueueTicket)
            .where(
                QueueTicket.service_id == ticket.service_id,
                QueueTicket.status == TicketStatus.SERVING.value,
            )
        )
        or 0
    )

    waiting_position = (
        db.scalar(
            select(func.count())
            .select_from(QueueTicket)
            .where(
                QueueTicket.service_id == ticket.service_id,
                QueueTicket.status == TicketStatus.WAITING.value,
                or_(
                    QueueTicket.created_at < ticket.created_at,
                    and_(
                        QueueTicket.created_at == ticket.created_at,
                        QueueTicket.id <= ticket.id,
                    ),
                ),
            )
        )
        or 0
    )

    position = serving_count + waiting_position
    estimated_wait_minutes = (
        max(position - 1, 0) * ticket.service.average_service_minutes
    )
    return position, estimated_wait_minutes


def build_ticket_response(
    ticket: QueueTicket,
    db: Session,
) -> TicketResponse:
    position, estimated_wait_minutes = calculate_queue_metrics(ticket, db)

    return TicketResponse(
        ticket_number=ticket.ticket_number,
        service_name=ticket.service.name,
        status=ticket.status,
        queue_position=position,
        estimated_wait_minutes=estimated_wait_minutes,
        created_at=ticket.created_at,
    )


def build_staff_ticket_response(
    ticket: QueueTicket,
    db: Session,
) -> StaffTicketResponse:
    position, estimated_wait_minutes = calculate_queue_metrics(ticket, db)

    return StaffTicketResponse(
        id=ticket.id,
        service_id=ticket.service_id,
        ticket_number=ticket.ticket_number,
        service_name=ticket.service.name,
        status=ticket.status,
        queue_position=position,
        estimated_wait_minutes=estimated_wait_minutes,
        created_at=ticket.created_at,
    )


def get_ticket_by_number_or_404(
    ticket_number: str,
    db: Session,
) -> QueueTicket:
    statement = (
        select(QueueTicket)
        .options(joinedload(QueueTicket.service))
        .where(QueueTicket.ticket_number == ticket_number)
    )
    ticket = db.scalar(statement)

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    return ticket


def transition_ticket_status(
    ticket: QueueTicket,
    target_status: TicketStatus,
    db: Session,
) -> QueueTicket:
    """Validate and apply a ticket status transition safely."""
    current_status = TicketStatus(ticket.status)
    allowed_targets = ALLOWED_TICKET_TRANSITIONS[current_status]

    if target_status not in allowed_targets:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot transition ticket from '{ticket.status}' "
                f"to '{target_status.value}'."
            ),
        )

    if target_status == TicketStatus.SERVING:
        existing_serving = db.scalar(
            select(QueueTicket.id).where(
                QueueTicket.service_id == ticket.service_id,
                QueueTicket.status == TicketStatus.SERVING.value,
            )
        )
        if existing_serving is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another ticket is already being served for this service.",
            )

    ticket.status = target_status.value

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another ticket is already being served for this service.",
        )

    db.refresh(ticket)
    return ticket


@app.post(
    "/api/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ticket(
    request: TicketCreate,
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
):
    service = db.get(Service, request.service_id)

    if service is None or not service.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The selected service is unavailable.",
        )

    ticket = QueueTicket(
        ticket_number=f"SQ-{service.id:02d}-{uuid4().hex[:6].upper()}",
        service_id=service.id,
        user_id=current_user.id,
    )

    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to create ticket due to a database constraint.",
        )

    db.refresh(ticket)
    return build_ticket_response(ticket, db)


@app.get("/api/tickets/my", response_model=list[TicketResponse])
def get_my_tickets(
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
):
    statement = (
        select(QueueTicket)
        .options(joinedload(QueueTicket.service))
        .where(QueueTicket.user_id == current_user.id)
        .order_by(QueueTicket.created_at.desc(), QueueTicket.id.desc())
    )
    tickets = db.scalars(statement).all()
    return [build_ticket_response(ticket, db) for ticket in tickets]


@app.get("/api/tickets", response_model=list[StaffTicketResponse])
def list_tickets(
    service_id: int | None = Query(default=None, gt=0),
    status_filter: TicketStatus = Query(
        default=TicketStatus.WAITING,
        alias="status",
    ),
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
    db: Session = Depends(get_db),
):
    if service_id is not None:
        ensure_service_access(current_user, service_id)
        if db.get(Service, service_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found.",
            )

    statement = (
        select(QueueTicket)
        .options(joinedload(QueueTicket.service))
        .where(QueueTicket.status == status_filter.value)
    )
    if service_id is not None:
        statement = statement.where(QueueTicket.service_id == service_id)
    elif current_user.role == UserRole.STAFF.value:
        assigned_service_ids = {
            assignment.service_id
            for assignment in current_user.service_assignments
        }
        if not assigned_service_ids:
            return []
        statement = statement.where(
            QueueTicket.service_id.in_(assigned_service_ids)
        )

    tickets = db.scalars(
        statement.order_by(QueueTicket.created_at.asc(), QueueTicket.id.asc())
    ).all()

    return [build_staff_ticket_response(ticket, db) for ticket in tickets]


@app.get("/api/tickets/{ticket_number}", response_model=TicketResponse)
def get_ticket(
    ticket_number: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = get_ticket_by_number_or_404(ticket_number, db)

    if current_user.role == UserRole.STUDENT.value:
        if ticket.user_id is None or ticket.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this ticket.",
            )
    else:
        ensure_service_access(current_user, ticket.service_id)

    return build_ticket_response(ticket, db)


@app.post(
    "/api/services/{service_id}/call-next",
    response_model=StaffTicketResponse,
)
def call_next_ticket(
    service_id: int,
    current_user: User = Depends(require_service_access),
    db: Session = Depends(get_db),
):
    service = db.get(Service, service_id)
    if service is None or not service.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The selected service is unavailable.",
        )

    existing_serving = db.scalar(
        select(QueueTicket.id).where(
            QueueTicket.service_id == service.id,
            QueueTicket.status == TicketStatus.SERVING.value,
        )
    )
    if existing_serving is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another ticket is already being served for this service.",
        )

    next_ticket = db.scalar(
        select(QueueTicket)
        .options(joinedload(QueueTicket.service))
        .where(
            QueueTicket.service_id == service.id,
            QueueTicket.status == TicketStatus.WAITING.value,
        )
        .order_by(QueueTicket.created_at.asc(), QueueTicket.id.asc())
        .limit(1)
    )
    if next_ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No waiting tickets in the queue for this service.",
        )

    transition_ticket_status(next_ticket, TicketStatus.SERVING, db)
    return build_staff_ticket_response(next_ticket, db)


@app.patch(
    "/api/tickets/{ticket_number}/complete",
    response_model=StaffTicketResponse,
)
def complete_ticket(
    ticket_number: str,
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
    db: Session = Depends(get_db),
):
    ticket = get_ticket_by_number_or_404(ticket_number, db)
    ensure_service_access(current_user, ticket.service_id)
    transition_ticket_status(ticket, TicketStatus.COMPLETED, db)
    return build_staff_ticket_response(ticket, db)


@app.patch(
    "/api/tickets/{ticket_number}/cancel",
    response_model=StaffTicketResponse,
)
def cancel_ticket(
    ticket_number: str,
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
    db: Session = Depends(get_db),
):
    ticket = get_ticket_by_number_or_404(ticket_number, db)
    ensure_service_access(current_user, ticket.service_id)
    transition_ticket_status(ticket, TicketStatus.CANCELLED, db)
    return build_staff_ticket_response(ticket, db)
