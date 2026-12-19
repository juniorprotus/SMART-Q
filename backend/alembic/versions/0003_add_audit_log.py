"""Add audit_log table for administrative action tracking.

Revision ID: 0003_add_audit_log
Revises: 0002_add_auth_models
Create Date: 2026-12-19 14:00:00.000000

Migration strategy
------------------
The application calls ``Base.metadata.create_all`` at startup, which will
create any table that is registered in the SQLAlchemy metadata but absent from
the database.  When ``AuditLog`` is added to ``app/models.py``, a first
application start-up after a code update will create ``audit_log`` before
Alembic has been run.  A subsequent ``alembic upgrade head`` must therefore
handle both states:

  * Table absent  → create it normally.
  * Table present → run ``_verify_existing_table()``, which checks every
    expected column (name, type family, nullability), the primary key, both
    foreign keys (target table, target column, ON DELETE action), all five
    expected indexes (name, covering column, uniqueness).  If any element is
    missing or incompatible the function raises a ``RuntimeError`` with a
    clear, actionable message; Alembic does not stamp the migration as applied.

Offline SQL mode (``alembic upgrade head --sql``)
-------------------------------------------------
``op.get_bind()`` returns a ``MockConnection`` in offline mode; calling
``sa.inspect()`` on it raises ``NoInspectionAvailable``.  When offline mode is
detected via ``alembic.context.is_offline_mode()``, the upgrade path skips
database inspection entirely and emits the DDL unconditionally.  Offline SQL
output is intended for review and manual application, not for idempotent
execution, so this is the correct trade-off.

Offline SQL for the 0003 step in isolation succeeds:

    alembic upgrade 0002_add_auth_models:0003_add_audit_log --sql

The full-chain command ``alembic upgrade head --sql`` (from an empty database)
fails at migration ``0002_add_auth_models`` with
``sqlalchemy.exc.NoInspectionAvailable`` because that migration calls
``sa.inspect(op.get_bind())`` without an offline guard.  This is a pre-existing
defect in ``0002`` and is not introduced or worsened by this migration.
Migration ``0003`` does not inherit the problem.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context as alembic_context
from alembic import op

# ---------------------------------------------------------------------------
# Revision identifiers
# ---------------------------------------------------------------------------

revision: str = "0003_add_audit_log"
down_revision: Union[str, Sequence[str], None] = "0002_add_auth_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ---------------------------------------------------------------------------
# Expected schema constants – single source of truth for upgrade and verify
# ---------------------------------------------------------------------------

_TABLE = "audit_log"

# (column_name, type_family_prefix, nullable)
# type_family_prefix is compared case-insensitively against str(col["type"]).
_EXPECTED_COLUMNS: list[tuple[str, str, bool]] = [
    ("id",              "INTEGER",     False),
    ("actor_id",        "INTEGER",     True),
    ("target_user_id",  "INTEGER",     True),
    ("action",          "VARCHAR",     False),
    ("detail",          "TEXT",        True),
    ("created_at",      "DATETIME",    False),
]

_EXPECTED_COLUMN_NAMES: frozenset[str] = frozenset(
    col[0] for col in _EXPECTED_COLUMNS
)

# Primary key column
_PK_COLUMN = "id"

# (constrained_column, referred_table, referred_column, ondelete_action)
_EXPECTED_FKS: list[tuple[str, str, str, str]] = [
    ("actor_id",       "users", "id", "SET NULL"),
    ("target_user_id", "users", "id", "SET NULL"),
]

# (index_name, covering_column, unique)
_INDEXES: list[tuple[str, str, bool]] = [
    ("ix_audit_log_id",             "id",             False),
    ("ix_audit_log_actor_id",       "actor_id",       False),
    ("ix_audit_log_target_user_id", "target_user_id", False),
    ("ix_audit_log_action",         "action",         False),
    ("ix_audit_log_created_at",     "created_at",     False),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_audit_log_table() -> None:
    """Emit DDL to create the audit_log table and all its indexes."""
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "target_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for index_name, column, unique in _INDEXES:
        op.create_index(index_name, _TABLE, [column], unique=unique)


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    """Fully verify an already-existing audit_log table.

    Checks every required schema element in this order:

    1. Column presence, type family, and nullability.
    2. Primary-key column.
    3. Foreign-key targets, referred columns, and ON DELETE actions.
    4. Index names, covering columns, and uniqueness.

    Raises ``RuntimeError`` with a clear, actionable message if any element is
    missing or incompatible.  The migration must not stamp itself as applied
    against an incompatible table.
    """
    inspector = sa.inspect(bind)
    errors: list[str] = []

    # ------------------------------------------------------------------
    # 1. Columns – presence, type family, nullability
    # ------------------------------------------------------------------
    db_cols: dict[str, dict] = {
        c["name"]: c for c in inspector.get_columns(_TABLE)
    }

    missing_cols = _EXPECTED_COLUMN_NAMES - set(db_cols)
    if missing_cols:
        errors.append(
            f"Missing column(s): {sorted(missing_cols)}"
        )

    for col_name, type_prefix, expected_nullable in _EXPECTED_COLUMNS:
        if col_name not in db_cols:
            continue  # already reported as missing above

        actual_type = str(db_cols[col_name]["type"]).upper()
        if not actual_type.startswith(type_prefix.upper()):
            errors.append(
                f"Column '{col_name}': expected type starting with "
                f"'{type_prefix}', got '{actual_type}'"
            )

        actual_nullable = db_cols[col_name]["nullable"]
        if actual_nullable != expected_nullable:
            errors.append(
                f"Column '{col_name}': expected nullable={expected_nullable}, "
                f"got nullable={actual_nullable}"
            )

    # ------------------------------------------------------------------
    # 2. Primary key
    # ------------------------------------------------------------------
    pk = inspector.get_pk_constraint(_TABLE)
    pk_cols = pk.get("constrained_columns", [])
    if _PK_COLUMN not in pk_cols:
        errors.append(
            f"Primary key: expected '{_PK_COLUMN}' in PK columns, "
            f"got {pk_cols}"
        )

    # ------------------------------------------------------------------
    # 3. Foreign keys – target table, target column, ON DELETE action
    # ------------------------------------------------------------------
    db_fks: dict[str, dict] = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys(_TABLE)
        if fk.get("constrained_columns")
    }

    for fk_col, ref_table, ref_col, expected_ondelete in _EXPECTED_FKS:
        if fk_col not in db_fks:
            errors.append(
                f"Foreign key on '{fk_col}': not found; "
                f"expected FK → {ref_table}.{ref_col} ON DELETE {expected_ondelete}"
            )
            continue

        fk = db_fks[fk_col]

        actual_ref_table = fk.get("referred_table", "")
        if actual_ref_table != ref_table:
            errors.append(
                f"Foreign key on '{fk_col}': expected referred_table="
                f"'{ref_table}', got '{actual_ref_table}'"
            )

        actual_ref_cols = fk.get("referred_columns", [])
        if ref_col not in actual_ref_cols:
            errors.append(
                f"Foreign key on '{fk_col}': expected referred_column="
                f"'{ref_col}', got {actual_ref_cols}"
            )

        actual_ondelete = fk.get("options", {}).get("ondelete") or ""
        if actual_ondelete.upper() != expected_ondelete.upper():
            errors.append(
                f"Foreign key on '{fk_col}': expected ON DELETE "
                f"'{expected_ondelete}', got '{actual_ondelete or 'NO ACTION'}'"
            )

    # ------------------------------------------------------------------
    # 4. Indexes – name, covering column, uniqueness
    # ------------------------------------------------------------------
    db_idxs: dict[str, dict] = {
        i["name"]: i for i in inspector.get_indexes(_TABLE)
    }

    for idx_name, covering_col, expected_unique in _INDEXES:
        if idx_name not in db_idxs:
            errors.append(
                f"Index '{idx_name}': not found; "
                f"expected index on column '{covering_col}'"
            )
            continue

        idx = db_idxs[idx_name]

        actual_cols = idx.get("column_names", [])
        if covering_col not in actual_cols:
            errors.append(
                f"Index '{idx_name}': expected to cover column "
                f"'{covering_col}', got {actual_cols}"
            )

        # SQLite returns unique as 0/1 or False/True
        actual_unique = bool(idx.get("unique", False))
        if actual_unique != expected_unique:
            errors.append(
                f"Index '{idx_name}': expected unique={expected_unique}, "
                f"got unique={actual_unique}"
            )

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------
    if errors:
        formatted = "\n  - ".join(errors)
        raise RuntimeError(
            f"Migration 0003_add_audit_log: table '{_TABLE}' already exists "
            f"but has an incompatible schema:\n  - {formatted}\n\n"
            f"Drop the '{_TABLE}' table manually and re-run "
            f"'alembic upgrade head', or investigate how the table was created."
        )


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------


def upgrade() -> None:
    """Create the audit_log table, or verify it fully if already present."""
    if alembic_context.is_offline_mode():
        # Offline mode: emit DDL unconditionally for SQL review purposes.
        # Schema verification requires a live database connection and is
        # skipped here.  Offline SQL output is not intended for idempotent
        # execution.
        _create_audit_log_table()
        return

    # Online mode: inspect the live database before making any changes.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if _TABLE in existing_tables:
        # Table already exists (most likely created by Base.metadata.create_all
        # on a first application start-up after the code update).  Verify its
        # complete schema before marking this migration as applied.
        _verify_existing_table(bind)
        # Schema is fully verified – nothing to create.
        return

    _create_audit_log_table()


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------


def downgrade() -> None:
    """Remove the audit_log table and all its indexes."""
    for index_name, _column, _unique in _INDEXES:
        op.drop_index(index_name, table_name=_TABLE)
    op.drop_table(_TABLE)
