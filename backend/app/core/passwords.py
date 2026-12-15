"""Argon2id password hashing and verification."""

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher()
# A random, process-local hash keeps unknown-user login attempts on the same path.
_dummy_password_hash = _password_hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    """Hash a password with Argon2id; plaintext is never persisted."""
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Return false for invalid or mismatched hashes without exposing details."""
    try:
        return _password_hasher.verify(hashed_password, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def dummy_password_hash() -> str:
    """Return the transient hash used to reduce login account-enumeration timing."""
    return _dummy_password_hash
