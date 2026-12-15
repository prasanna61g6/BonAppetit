
import re
from getpass import getpass

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from models.user import User
from security import hash_password


def create_owner():
    db = SessionLocal()

    try:
        print("\n=== Bon Apetite | Owner Account Setup ===\n")

        email = input("Enter owner login email: ").strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            print("Invalid email address.")
            return

        existing_user = db.query(User).filter(
            func.lower(User.email) == email
        ).first()

        if existing_user:
            print("An account with this email already exists.")
            print("No changes were made.")
            return

        password = getpass("Create owner password: ")
        confirm_password = getpass("Confirm owner password: ")

        if len(password) < 8 or len(password) > 128:
            print("Password must contain between 8 and 128 characters.")
            return

        if password != confirm_password:
            print("Passwords do not match.")
            return

        owner = User(
            email=email,
            password_hash=hash_password(password),
            role="owner",
            customer_id=None,
            is_active=True
        )

        db.add(owner)
        db.commit()

        print("\nOwner account created successfully!")
        print("Login email:", email)
        print("Role: owner")
        print("You can now log in using your owner credentials.")

    except IntegrityError:
        db.rollback()
        print("An account with this email may already exist.")

    except Exception as error:
        db.rollback()
        print("Owner account creation failed:", error)

    finally:
        db.close()


if __name__ == "__main__":
    create_owner()
