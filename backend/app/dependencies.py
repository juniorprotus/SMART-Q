from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import User, UserRole
from app.schemas import UserProfileResponse
from app.security import decode_access_token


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
