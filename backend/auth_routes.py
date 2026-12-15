
import os

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import SessionLocal
from models.user import User

from schemas.auth import (
    CustomerRegister,
    LoginRequest,
    OwnerOTPVerify,
    TokenResponse,
    UserResponse
)

from services.auth_service import (
    register_customer,
    authenticate_user,
    create_access_token,
    generate_owner_otp,
    verify_owner_otp
)


router = APIRouter(prefix="/auth", tags=["Authentication"])

bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_auth_db)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    secret_key = os.getenv("JWT_SECRET_KEY")
    algorithm = os.getenv("JWT_ALGORITHM", "HS256")

    if not secret_key:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    try:
        payload = jwt.decode(
            credentials.credentials,
            secret_key,
            algorithms=[algorithm]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token."
            )

        user = db.query(User).filter(
            User.id == int(user_id)
        ).first()

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User account not found or inactive."
        )

    return user


def require_role(*allowed_roles: str):
    def role_checker(
        current_user: User = Depends(get_current_user)
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this resource."
            )

        return current_user

    return role_checker


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201
)
def register(
    data: CustomerRegister,
    db: Session = Depends(get_auth_db)
):
    return register_customer(db, data)


@router.post("/login")
def login(
    data: LoginRequest,
    db: Session = Depends(get_auth_db)
):
    user = authenticate_user(
        db,
        data.email,
        data.password
    )

    if user.role == "owner":
        return generate_owner_otp(db, user)

    token = create_access_token(user)

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@router.post(
    "/verify-owner-otp",
    response_model=TokenResponse
)
def verify_owner_login_otp(
    data: OwnerOTPVerify,
    db: Session = Depends(get_auth_db)
):
    token = verify_owner_otp(
        db,
        data.email,
        data.otp
    )

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user
