import re
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_and_validate_email(value: str) -> str:
    normalized = value.strip().lower()
    if len(normalized) > 255 or not EMAIL_PATTERN.match(normalized):
        raise ValueError("Please provide a valid email address.")
    return normalized


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    average_service_minutes: int
    is_active: bool


class TicketCreate(BaseModel):
    service_id: int


class TicketResponse(BaseModel):
    ticket_number: str
    service_name: str
    status: str
    queue_position: int
    estimated_wait_minutes: int
    created_at: datetime


class StaffTicketResponse(TicketResponse):
    id: int
    service_id: int


class UserRegisterRequest(BaseModel):
    email: str
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    university_id: str | None = Field(default=None, max_length=50)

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

    @field_validator("university_id")
    @classmethod
    def validate_university_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class UserLoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    assigned_service_ids: list[int]


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class ServiceAssignmentSummary(BaseModel):
    assignment_id: int
    user_id: int
    email: str
    full_name: str
    role: str


class AdminServiceResponse(BaseModel):
    id: int
    name: str
    description: str
    average_service_minutes: int
    is_active: bool
    assignments: list[ServiceAssignmentSummary] = []


class ServiceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=100)
    description: str = Field(default="", max_length=255)
    average_service_minutes: int = Field(gt=0, le=1440)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Service name cannot be blank.")
        if len(stripped) > 100:
            raise ValueError("Service name must not exceed 100 characters.")
        return stripped

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return value.strip()


class ServiceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    average_service_minutes: int | None = Field(default=None, gt=0, le=1440)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        stripped = value.strip()
        if not stripped:
            raise ValueError("Service name cannot be blank.")
        if len(stripped) > 100:
            raise ValueError("Service name must not exceed 100 characters.")
        return stripped

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return value.strip()

    @model_validator(mode="after")
    def reject_empty_update(self):
        if (
            self.name is None
            and self.description is None
            and self.average_service_minutes is None
        ):
            raise ValueError("At least one field must be provided to update a service.")
        return self


class ServiceStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool