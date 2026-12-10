from argparse import ArgumentParser
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.security import passwords
from app.database.connection import build_engine
from app.models.identity import AuditLog, Role, User
from app.schemas.auth import Registration


def main() -> None:
    parser = ArgumentParser(description="Provision a government administrator")
    parser.add_argument("email")
    email = parser.parse_args().email
    password = getpass("New password: ")
    if getpass("Confirm password: ") != password:
        parser.error("Passwords do not match")
    try:
        account = Registration(email=email, password=password)
    except ValidationError:
        parser.error("Enter a valid email and a password of 12 to 128 characters")

    engine = build_engine(load_settings().database_url)
    try:
        with Session(engine) as db:
            user = User(email=account.email, password_hash=passwords.hash(password), role=Role.GOVERNMENT_ADMIN)
            db.add(user)
            db.flush()
            db.add(AuditLog(target_id=user.id, action="auth.government_account_provisioned"))
            db.commit()
    except IntegrityError:
        parser.error("Account already exists")
    finally:
        engine.dispose()
    print("Government administrator created")


if __name__ == "__main__":
    main()
