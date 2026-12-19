
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UserRole(str, Enum):
    STUDENT = "student"
    STAFF = "staff"
    ADMIN = "admin"


class TicketStatus(str, Enum):
    WAITING = "waiting"
    SERVING = "serving"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


ALLOWED_TICKET_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.WAITING: {TicketStatus.SERVING, TicketStatus.CANCELLED},
    TicketStatus.SERVING: {TicketStatus.COMPLETED},
    TicketStatus.COMPLETED: set(),
    TicketStatus.CANCELLED: set(),
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    university_id: Mapped[str | None] = mapped_column(
        String(50), unique=True, nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(20), default=UserRole.STUDENT.value, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    tickets: Mapped[list["QueueTicket"]] = relationship(back_populates="user")
    service_assignments: Mapped[list["StaffServiceAssignment"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    average_service_minutes: Mapped[int] = mapped_column(
        Integer, default=5, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    tickets: Mapped[list["QueueTicket"]] = relationship(
        back_populates="service"
    )
    staff_assignments: Mapped[list["StaffServiceAssignment"]] = relationship(
        back_populates="service",
        cascade="all, delete-orphan",
    )


class StaffServiceAssignment(Base):
    __tablename__ = "staff_service_assignments"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "service_id",
            name="uq_staff_service_assignment",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id"), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="service_assignments")
    service: Mapped["Service"] = relationship(
        back_populates="staff_assignments"
    )


class QueueTicket(Base):
    __tablename__ = "queue_tickets"
    __table_args__ = (
        Index(
            "uq_queue_tickets_one_serving_per_service",
            "service_id",
            unique=True,
            sqlite_where=text("status = 'serving'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ticket_number: Mapped[str] = mapped_column(
        String(30), unique=True, index=True, nullable=False
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default=TicketStatus.WAITING.value, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    service: Mapped["Service"] = relationship(back_populates="tickets")
    user: Mapped["User | None"] = relationship(back_populates="tickets")


class AuditLog(Base):
    """Record of privileged administrative actions.

    actor_id and target_user_id are set to NULL via ON DELETE SET NULL when
    the referenced user row is deleted, preserving the audit record.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_actor_id", "actor_id"),
        Index("ix_audit_log_target_user_id", "target_user_id"),
        Index("ix_audit_log_action", "action"),
        Index("ix_audit_log_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
