"""Provide an ephemeral signing key when running tests without local secrets."""

import os
import secrets

os.environ.setdefault("JWT_SECRET_KEY", secrets.token_urlsafe(48))
