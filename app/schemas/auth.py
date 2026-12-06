"""
SmartFace Attend - Authentication Schemas
Pydantic models for login request/response, token, and user profile.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, field_validator


# ─── Request Schemas ──────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    """Payload for POST /api/auth/login"""
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Password cannot be empty.")
        return v


class CreateUserRequest(BaseModel):
    """Admin-only: Create a new user account (admin or teacher)."""
    name: str
    email: EmailStr
    password: str
    role: str = "teacher"

    @field_validator("role")
    @classmethod
    def role_must_be_valid(cls, v: str) -> str:
        if v not in ("admin", "teacher"):
            raise ValueError("Role must be 'admin' or 'teacher'.")
        return v

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("Password must be at least 6 characters.")
        return v


class ChangePasswordRequest(BaseModel):
    """Authenticated user: change own password."""
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def new_password_min_length(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("New password must be at least 6 characters.")
        return v


# ─── Response Schemas ─────────────────────────────────────────────────────────

class UserProfile(BaseModel):
    """Public user profile embedded in auth responses."""
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    """Response payload for successful login."""
    success: bool = True
    message: str
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserProfile


class MeResponse(BaseModel):
    """Response for GET /api/auth/me — current user's profile."""
    success: bool = True
    user: UserProfile


class LogoutResponse(BaseModel):
    """Response for POST /api/auth/logout."""
    success: bool = True
    message: str


class UserListResponse(BaseModel):
    """Admin: list of all users."""
    success: bool = True
    total: int
    users: list[UserProfile]


class CreateUserResponse(BaseModel):
    """Admin: newly created user."""
    success: bool = True
    message: str
    user: UserProfile
