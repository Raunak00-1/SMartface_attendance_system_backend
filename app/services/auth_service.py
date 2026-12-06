"""
SmartFace Attend - Authentication Service
Business logic for user login, registration, password management.
"""
import os
from typing import Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.user import User
from app.core.security import hash_password, verify_password, create_access_token

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))


def login_user(db: Session, email: str, password: str) -> dict:
    """
    Authenticate a user by email and password.
    Returns token data on success or raises HTTPException on failure.
    """
    user = db.query(User).filter(User.email == email.lower().strip()).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact administrator.",
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        name=user.name,
    )

    return {
        "success": True,
        "message": f"Welcome back, {user.name}!",
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": user,
    }


def create_user(
    db: Session,
    name: str,
    email: str,
    password: str,
    role: str = "teacher",
) -> User:
    """
    Admin operation: Create a new user account.
    Prevents duplicate emails.
    """
    email = email.lower().strip()

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A user with email '{email}' already exists.",
        )

    user = User(
        name=name.strip(),
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_all_users(db: Session) -> list[User]:
    """Admin: Retrieve all user accounts."""
    return db.query(User).order_by(User.created_at.desc()).all()


def get_user_by_id(db: Session, user_id: int) -> User:
    """Fetch a user by ID, raises 404 if not found."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found.",
        )
    return user


def change_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    """Allow an authenticated user to change their own password."""
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )
    user.password_hash = hash_password(new_password)
    db.commit()


def deactivate_user(db: Session, user_id: int) -> User:
    """Admin: Deactivate a user account (soft delete)."""
    user = get_user_by_id(db, user_id)
    user.is_active = False
    db.commit()
    db.refresh(user)
    return user


def ensure_default_admin(db: Session) -> None:
    """
    Seed an initial admin account if no admin exists.
    Email/password env variables se aate hain: ADMIN_EMAIL, ADMIN_PASSWORD
    (set na ho to admin@smartface.com / admin123 - sirf local testing ke liye).
    """
    admin_exists = db.query(User).filter(User.role == "admin").first()
    if not admin_exists:
        email = os.getenv("ADMIN_EMAIL", "admin@smartface.com")
        password = os.getenv("ADMIN_PASSWORD", "admin123")
        admin = User(
            name="Admin",
            email=email,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        print(f"Default admin created: {email}")
