
import os
import hmac
import hashlib
import secrets

from datetime import datetime, timedelta, timezone

import jwt

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.customer import Customer
from models.user import User
from models.owner_otp import OwnerOTP

from security import hash_password, verify_password
from services.email_service import send_otp_email


def register_customer(db: Session, data) -> User:
    email = data.email.strip().lower()

    existing_user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    customer_by_phone = db.query(Customer).filter(
        Customer.phone == data.phone
    ).first()

    customer_by_email = db.query(Customer).filter(
        func.lower(Customer.email) == email
    ).first()

    if customer_by_email and (
        not customer_by_phone
        or customer_by_email.id != customer_by_phone.id
    ):
        raise HTTPException(
            status_code=409,
            detail="This email is already associated with another customer."
        )

    if customer_by_phone and customer_by_phone.email:
        if customer_by_phone.email.lower() != email:
            raise HTTPException(
                status_code=409,
                detail="This phone number is already associated with another email."
            )

    try:
        if customer_by_phone:
            customer = customer_by_phone
            if not customer.email:
                customer.email = email
        else:
            customer = Customer(
                name=data.name,
                phone=data.phone,
                email=email
            )
            db.add(customer)
            db.flush()

        user = User(
            email=email,
            password_hash=hash_password(data.password),
            role="customer",
            customer_id=customer.id,
            is_active=True
        )

        db.add(user)
        db.commit()
        db.refresh(user)

        return user

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account or customer record already exists."
        )

    except Exception:
        db.rollback()
        raise


def authenticate_user(db: Session, email: str, password: str) -> User:
    email = email.strip().lower()

    user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="This account is inactive."
        )

    return user


def hash_owner_otp(user_id: int, otp: str) -> str:
    secret_key = os.getenv("JWT_SECRET_KEY")

    if not secret_key:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    message = f"owner-login:{user_id}:{otp}".encode("utf-8")

    return hmac.new(
        secret_key.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()


def generate_owner_otp(db: Session, user: User):
    if user.role != "owner":
        raise HTTPException(
            status_code=403,
            detail="OTP verification is only for owner accounts."
        )

    now = datetime.now(timezone.utc)

    try:
        locked_user = db.query(User).filter(
            User.id == user.id
        ).with_for_update().first()

        if not locked_user or not locked_user.is_active:
            raise HTTPException(
                status_code=403,
                detail="This owner account is inactive."
            )

        one_hour_ago = now - timedelta(hours=1)
        one_day_ago = now - timedelta(days=1)

        db.query(OwnerOTP).filter(
            OwnerOTP.user_id == user.id,
            OwnerOTP.created_at < one_day_ago
        ).delete(synchronize_session=False)

        latest_otp = db.query(OwnerOTP).filter(
            OwnerOTP.user_id == user.id
        ).order_by(
            OwnerOTP.created_at.desc()
        ).first()

        if latest_otp and latest_otp.created_at:
            created_at = latest_otp.created_at

            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)

            if now - created_at < timedelta(seconds=60):
                raise HTTPException(
                    status_code=429,
                    detail="Please wait 60 seconds before requesting another OTP."
                )

        recent_requests = db.query(OwnerOTP).filter(
            OwnerOTP.user_id == user.id,
            OwnerOTP.created_at >= one_hour_ago
        ).count()

        if recent_requests >= 5:
            raise HTTPException(
                status_code=429,
                detail="You have reached the OTP request limit. Please try again later."
            )

        db.query(OwnerOTP).filter(
            OwnerOTP.user_id == user.id,
            OwnerOTP.is_used.is_(False)
        ).update(
            {"is_used": True},
            synchronize_session=False
        )

        otp = f"{secrets.randbelow(1000000):06d}"

        otp_record = OwnerOTP(
            user_id=user.id,
            otp_hash=hash_owner_otp(user.id, otp),
            expires_at=now + timedelta(minutes=5),
            attempts=0,
            is_used=False
        )

        db.add(otp_record)
        db.commit()
        db.refresh(otp_record)

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

    try:
        send_otp_email(user.email, otp)

    except Exception:
        otp_record.is_used = True
        db.commit()

        raise HTTPException(
            status_code=503,
            detail="Unable to send the verification email. Please try again later."
        )

    return {
        "message": "An OTP has been sent to your registered email address.",
        "requires_otp": True
    }


def verify_owner_otp(db: Session, email: str, otp: str) -> str:
    email = email.strip().lower()

    user = db.query(User).filter(
        func.lower(User.email) == email,
        User.role == "owner"
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired OTP."
        )

    otp_record = db.query(OwnerOTP).filter(
        OwnerOTP.user_id == user.id,
        OwnerOTP.is_used.is_(False)
    ).order_by(
        OwnerOTP.created_at.desc()
    ).with_for_update().first()

    if not otp_record:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired OTP."
        )

    now = datetime.now(timezone.utc)
    expires_at = otp_record.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now >= expires_at:
        otp_record.is_used = True
        db.commit()

        raise HTTPException(
            status_code=401,
            detail="OTP has expired. Please log in again."
        )

    if otp_record.attempts >= 5:
        otp_record.is_used = True
        db.commit()

        raise HTTPException(
            status_code=429,
            detail="Too many incorrect attempts. Please log in again."
        )

    submitted_hash = hash_owner_otp(user.id, otp)

    if not hmac.compare_digest(
        submitted_hash,
        otp_record.otp_hash
    ):
        otp_record.attempts += 1

        if otp_record.attempts >= 5:
            otp_record.is_used = True

        db.commit()

        raise HTTPException(
            status_code=401,
            detail="Incorrect OTP."
        )

    otp_record.is_used = True
    db.commit()

    return create_access_token(user)


def create_access_token(user: User) -> str:
    secret_key = os.getenv("JWT_SECRET_KEY")

    if not secret_key:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    algorithm = os.getenv("JWT_ALGORITHM", "HS256")
    expire_minutes = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    )

    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=expire_minutes
    )

    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": expires_at
    }

    return jwt.encode(
        payload,
        secret_key,
        algorithm=algorithm
    )
