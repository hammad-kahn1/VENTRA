"""Interactive bootstrap for the first administrator; no default credentials."""

import argparse
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text

from app.core.passwords import hash_password
from app.database.session import get_session_factory
from app.models.identity import Role, User, UserRole
from app.services.audit import record_audit_event

_BOOTSTRAP_LOCK_ID = 0x56454E545241


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the first VENTRA administrator.")
    parser.add_argument("--email", required=True, help="Email address for the administrator")
    args = parser.parse_args()

    try:
        email = str(TypeAdapter(EmailStr).validate_python(args.email)).strip().casefold()
    except ValidationError:
        print("ERROR: INVALID_EMAIL")
        return 2

    password = getpass("Choose administrator password (12-128 characters): ")
    confirmation = getpass("Confirm administrator password: ")
    if len(password) < 12 or len(password) > 128 or password != confirmation:
        print("ERROR: PASSWORD_POLICY_OR_CONFIRMATION_FAILED")
        return 2

    try:
        with get_session_factory()() as session, session.begin():
            # Serialize concurrent bootstrap attempts on PostgreSQL.
            session.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": _BOOTSTRAP_LOCK_ID},
            )
            admin_role = session.scalar(select(Role).where(Role.name == "admin"))
            if admin_role is None:
                print("ERROR: RUN_IDENTITY_MIGRATION_FIRST")
                return 1

            existing_admin = session.scalar(
                select(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .where(UserRole.role_id == admin_role.id)
                .limit(1)
            )
            if existing_admin is not None:
                print("ERROR: ADMINISTRATOR_ALREADY_EXISTS")
                return 1

            user = User(email=email, hashed_password=hash_password(password))
            session.add(user)
            session.flush()
            session.add(UserRole(user_id=user.id, role_id=admin_role.id))
            record_audit_event(
                session,
                actor_id=None,
                action="user.created",
                entity_type="user",
                entity_id=user.id,
                metadata={"source": "interactive_bootstrap"},
            )
            record_audit_event(
                session,
                actor_id=None,
                action="user.role_assigned",
                entity_type="user",
                entity_id=user.id,
                metadata={"role": "admin", "source": "interactive_bootstrap"},
            )
        print("SUCCESS: ADMINISTRATOR_CREATED")
        return 0
    except Exception:
        # Avoid printing driver diagnostics that can contain connection details.
        print("ERROR: ADMINISTRATOR_BOOTSTRAP_FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
