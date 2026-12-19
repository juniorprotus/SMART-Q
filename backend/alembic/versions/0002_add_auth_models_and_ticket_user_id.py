"""Add User, StaffServiceAssignment, and nullable QueueTicket.user_id.

Revision ID: 0002_add_auth_models
Revises: 0001_initial_queue
Create Date: 2026-12-12 03:05:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0002_add_auth_models"
down_revision: Union[str, Sequence[str], None] = "0001_initial_queue"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add users, staff_service_assignments, and queue_tickets.user_id."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("full_name", sa.String(length=150), nullable=False),
            sa.Column("university_id", sa.String(length=50), nullable=True),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("university_id"),
        )
        op.create_index("ix_users_id", "users", ["id"], unique=False)
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    if "staff_service_assignments" not in existing_tables:
        op.create_table(
            "staff_service_assignments",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("service_id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["service_id"], ["services.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "user_id",
                "service_id",
                name="uq_staff_service_assignment",
            ),
        )
        op.create_index(
            "ix_staff_service_assignments_id",
            "staff_service_assignments",
            ["id"],
            unique=False,
        )

    ticket_columns = {
        col["name"] for col in inspector.get_columns("queue_tickets")
    }
    if "user_id" not in ticket_columns:
        with op.batch_alter_table("queue_tickets", schema=None) as batch_op:
            batch_op.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
            batch_op.create_index(
                "ix_queue_tickets_user_id", ["user_id"], unique=False
            )
            batch_op.create_foreign_key(
                "fk_queue_tickets_user_id_users",
                "users",
                ["user_id"],
                ["id"],
            )

    # Ensure SQLite partial unique index retains its WHERE clause after batch alter.
    op.execute(
        "DROP INDEX IF EXISTS uq_queue_tickets_one_serving_per_service"
    )
    op.create_index(
        "uq_queue_tickets_one_serving_per_service",
        "queue_tickets",
        ["service_id"],
        unique=True,
        sqlite_where=sa.text("status = 'serving'"),
    )


def downgrade() -> None:
    """Remove auth tables and queue_tickets.user_id."""
    with op.batch_alter_table("queue_tickets", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_queue_tickets_user_id_users", type_="foreignkey"
        )
        batch_op.drop_index("ix_queue_tickets_user_id")
        batch_op.drop_column("user_id")

    op.execute(
        "DROP INDEX IF EXISTS uq_queue_tickets_one_serving_per_service"
    )
    op.create_index(
        "uq_queue_tickets_one_serving_per_service",
        "queue_tickets",
        ["service_id"],
        unique=True,
        sqlite_where=sa.text("status = 'serving'"),
    )

    op.drop_index(
        "ix_staff_service_assignments_id",
        table_name="staff_service_assignments",
    )
    op.drop_table("staff_service_assignments")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
