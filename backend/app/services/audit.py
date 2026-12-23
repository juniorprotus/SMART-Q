import json
import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import AuditLog


# Predictable, documented action names for administrative operations.
AUDIT_ACTION_USER_CREATE = "user.create"
AUDIT_ACTION_USER_UPDATE = "user.update"
AUDIT_ACTION_USER_DELETE = "user.delete"
AUDIT_ACTION_USER_ACTIVATE = "user.activate"
AUDIT_ACTION_USER_DEACTIVATE = "user.deactivate"
AUDIT_ACTION_USER_ROLE_CHANGE = "user.role_change"
AUDIT_ACTION_STAFF_ASSIGNMENT_CREATE = "staff_assignment.create"
AUDIT_ACTION_STAFF_ASSIGNMENT_DELETE = "staff_assignment.delete"
AUDIT_ACTION_ADMIN_PROVISIONED = "admin.provisioned"
AUDIT_ACTION_ADMIN_CREATED = "admin.created"
AUDIT_ACTION_ADMIN_ACTIVATED = "admin.activated"
AUDIT_ACTION_ADMIN_DEACTIVATED = "admin.deactivated"
AUDIT_ACTION_ADMIN_ROLE_CHANGED = "admin.role_changed"
AUDIT_ACTION_SERVICE_CREATE = "service.create"
AUDIT_ACTION_SERVICE_UPDATE = "service.update"
AUDIT_ACTION_SERVICE_ACTIVATE = "service.activate"
AUDIT_ACTION_SERVICE_DEACTIVATE = "service.deactivate"
AUDIT_ACTION_TICKET_CREATE = "ticket.create"
AUDIT_ACTION_TICKET_CALL_NEXT = "ticket.call_next"
AUDIT_ACTION_TICKET_COMPLETE = "ticket.complete"
AUDIT_ACTION_TICKET_CANCEL = "ticket.cancel"


def _normalize_key(key: str) -> str:
    """Normalize a dictionary key for sensitive-key matching.

    Lowercases the key, splits camelCase boundaries (``passwordHash`` ->
    ``password_hash``), and removes all non-alphanumeric separators
    (``_``, ``-``, space).  This ensures that ``passwordHash``,
    ``PASSWORD_HASH``, ``password-hash`` and ``passwordhash`` all map to the
    same normalized form and cannot bypass filtering through capitalization or
    separator variations.
    """
    # Split camelCase: insert '_' before an uppercase letter preceded by
    # a lowercase letter or digit.
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key)
    # Lowercase and strip every non-alphanumeric character.
    return re.sub(r"[^a-z0-9]", "", split.lower())


# Dictionary keys that must never be persisted in audit details.
# Stored in normalized form so case/separator variations are matched exactly.
# Compound forms (e.g. "passwordhash", "accesstoken") are included so that
# "password_hash", "passwordHash", "access_token", "accessToken" etc. all
# resolve to a member of this set.  Exact matching avoids false positives on
# harmless keys such as "tokens" (which would wrongly match a prefix of
# "token").
_SENSITIVE_KEYS: frozenset[str] = frozenset(
    _normalize_key(name)
    for name in (
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "jwt",
        "secret",
        "secret_key",
        "authorization",
        "api_key",
        "client_secret",
        "private_key",
        "credentials",
        "authorization_header",
    )
)


def _is_sensitive_key(key: str) -> bool:
    """Return True if ``key`` is a sensitive key (exact normalized match)."""
    return _normalize_key(key) in _SENSITIVE_KEYS


def _sanitize_value(value: Any) -> Any:
    """Recursively remove sensitive keys from a JSON-serializable value."""
    if isinstance(value, dict):
        return {
            key: _sanitize_value(val)
            for key, val in value.items()
            if not _is_sensitive_key(key)
        }
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def log_action(
    db: Session,
    action: str,
    *,
    actor_id: Optional[int] = None,
    target_user_id: Optional[int] = None,
    detail: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Stage an audit record on the supplied SQLAlchemy session.

    The record is added to the session but is NOT committed, rolled back, or
    otherwise finalized. The caller owns the transaction and must commit or
    roll back. This guarantees that the business operation and its audit
    record are committed atomically: if the operation fails, neither is
    persisted.

    Parameters
    ----------
    db:
        SQLAlchemy session to stage the record on.
    action:
        Predictable action name (max 80 characters).
    actor_id:
        ID of the user performing the action, or None.
    target_user_id:
        ID of the user the action targets, or None.
    detail:
        Optional structured metadata, serialized to JSON and stored in
        ``AuditLog.detail``. Sensitive keys are scrubbed before storage.

    Returns
    -------
    AuditLog
        The staged (pending) audit record instance.
    """
    # Validate action name.
    if not isinstance(action, str) or not action.strip():
        raise ValueError("action must be a non-empty string")
    action = action.strip()
    if len(action) > 80:
        raise ValueError("action must not exceed 80 characters")

    # Validate actor_id.
    if actor_id is not None:
        if isinstance(actor_id, bool) or not isinstance(actor_id, int):
            raise ValueError("actor_id must be an integer or None")
        if actor_id <= 0:
            raise ValueError("actor_id must be a positive integer")

    # Validate target_user_id.
    if target_user_id is not None:
        if isinstance(target_user_id, bool) or not isinstance(target_user_id, int):
            raise ValueError("target_user_id must be an integer or None")
        if target_user_id <= 0:
            raise ValueError("target_user_id must be a positive integer")

    # Sanitize and serialize metadata.
    sanitized = _sanitize_value(detail or {})
    detail_json = json.dumps(sanitized, default=str) if sanitized else None

    audit = AuditLog(
        actor_id=actor_id,
        target_user_id=target_user_id,
        action=action,
        detail=detail_json,
    )
    db.add(audit)
    return audit
