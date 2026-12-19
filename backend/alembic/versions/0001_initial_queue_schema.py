"""Initial SMART-Q queue schema baseline.

Revision ID: 0001_initial_queue
Revises:
Create Date: 2026-12-12 03:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001_initial_queue"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial services and queue_tickets tables."""
    op.create_table(
        "services",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("average_service_minutes", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_services_id", "services", ["id"], unique=False)

    op.create_table(
        "queue_tickets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ticket_number", sa.String(length=30), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_queue_tickets_id", "queue_tickets", ["id"], unique=False)
    op.create_index(
        "ix_queue_tickets_ticket_number",
        "queue_tickets",
        ["ticket_number"],
        unique=True,
    )
    op.create_index(
        "uq_queue_tickets_one_serving_per_service",
        "queue_tickets",
        ["service_id"],
        unique=True,
        sqlite_where=sa.text("status = 'serving'"),
    )


def downgrade() -> None:
    """Drop initial queue tables."""
    op.drop_index(
        "uq_queue_tickets_one_serving_per_service",
        table_name="queue_tickets",
    )
    op.drop_index("ix_queue_tickets_ticket_number", table_name="queue_tickets")
    op.drop_index("ix_queue_tickets_id", table_name="queue_tickets")
    op.drop_table("queue_tickets")
    op.drop_index("ix_services_id", table_name="services")
    op.drop_table("services")
