"""
SmartFace Attend - Authentication Routes
POST /api/auth/login     — Public login
POST /api/auth/logout    — Token invalidation notice (client-side)
GET  /api/auth/me        — Get current user profile
GET  /api/auth/users     — Admin: list all users
POST /api/auth/users     — Admin: create user
POST /api/auth/change-password — Authenticated: change password
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.security import get_current_user, require_admin
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    MeResponse,
    LogoutResponse,
    CreateUserRequest,
    CreateUserResponse,
    UserListResponse,
    UserProfile,
    ChangePasswordRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="User login",
    description=(
        "Authenticate with email and password. Returns a JWT Bearer token. "
        "Include this token in the `Authorization: Bearer <token>` header for protected routes."
    ),
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    result = auth_service.login_user(
        db=db,
        email=payload.email,
        password=payload.password,
    )
    return result


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout (client-side token invalidation)",
    description=(
        "Signals logout intent. JWT tokens are stateless — the client must delete "
        "the stored token on logout. This endpoint exists for audit/logging clarity."
    ),
)
def logout(current_user: User = Depends(get_current_user)):
    return {
        "success": True,
        "message": f"Goodbye, {current_user.name}. You have been logged out successfully.",
    }


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current user profile",
    description="Returns the authenticated user's profile based on the JWT token.",
)
def get_me(current_user: User = Depends(get_current_user)):
    return {"success": True, "user": current_user}


@router.get(
    "/users",
    response_model=UserListResponse,
    summary="[Admin] List all user accounts",
    description="Admin-only: Returns all registered admin and teacher accounts.",
)
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    users = auth_service.get_all_users(db)
    return {"success": True, "total": len(users), "users": users}


@router.post(
    "/users",
    response_model=CreateUserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="[Admin] Create a new user account",
    description="Admin-only: Creates a new teacher or admin account with a hashed password.",
)
def create_user(
    payload: CreateUserRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    user = auth_service.create_user(
        db=db,
        name=payload.name,
        email=payload.email,
        password=payload.password,
        role=payload.role,
    )
    return {
        "success": True,
        "message": f"User '{user.name}' ({user.role}) created successfully.",
        "user": user,
    }


@router.post(
    "/change-password",
    summary="Change own password",
    description="Authenticated users can change their own password. Requires current password verification.",
)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    auth_service.change_password(
        db=db,
        user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return {"success": True, "message": "Password changed successfully."}


@router.delete(
    "/users/{user_id}",
    summary="[Admin] Deactivate a user account",
    description="Admin-only: Deactivates a user account (soft delete). The user can no longer login.",
)
def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account.",
        )
    user = auth_service.deactivate_user(db, user_id)
    return {
        "success": True,
        "message": f"User '{user.name}' has been deactivated.",
        "user_id": user.id,
    }
