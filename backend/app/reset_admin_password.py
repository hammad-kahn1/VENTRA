"""Privileged recovery for an existing administrator account."""

import argparse
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.passwords import hash_password
from app.database.session import get_session_factory
from app.models.identity import Role, User, UserRole
from app.services.audit import record_audit_event

_RESET_LOCK_ID = 0x56454E545241


def reset_admin_password(session: Session, email: str, password: str) -> bool:
    """Reset only an existing administrator and revoke all of their old sessions."""
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": _RESET_LOCK_ID},
        )

    admin_role = session.scalar(select(Role).where(Role.name == "admin"))
    if admin_role is None:
        return False

    user = session.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(User.email == email, UserRole.role_id == admin_role.id)
        .with_for_update()
    )
    if user is None:
        return False

    user.hashed_password = hash_password(password)
    user.token_version += 1
    record_audit_event(
        session,
        actor_id=None,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
        metadata={"source": "interactive_admin_recovery"},
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reset an existing administrator password with database access."
    )
    parser.add_argument("--email", required=True, help="Email address for the administrator")
    args = parser.parse_args()

    try:
        email = str(TypeAdapter(EmailStr).validate_python(args.email)).strip().casefold()
    except ValidationError:
        print("ERROR: INVALID_EMAIL")
        return 2

    password = getpass("Choose new administrator password (12-128 characters): ")
    confirmation = getpass("Confirm new administrator password: ")
    if len(password) < 12 or len(password) > 128 or password != confirmation:
        print("ERROR: PASSWORD_POLICY_OR_CONFIRMATION_FAILED")
        return 2

    try:
        with get_session_factory()() as session, session.begin():
            if not reset_admin_password(session, email, password):
                print("ERROR: ADMINISTRATOR_NOT_FOUND")
                return 1
        print("SUCCESS: ADMINISTRATOR_PASSWORD_RESET")
        return 0
    except Exception:
        # Keep driver diagnostics and submitted credentials out of terminal output.
        print("ERROR: ADMINISTRATOR_PASSWORD_RESET_FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
