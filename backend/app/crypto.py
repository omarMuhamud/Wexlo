"""Encrypt secrets at rest (Plaid access tokens) with a key derived from SECRET_KEY."""

import base64
import hashlib
import os

from cryptography.fernet import Fernet


def _fernet() -> Fernet:
    secret = os.getenv("SECRET_KEY", "")
    if not secret or secret == "change-me-to-a-long-random-string":
        # Fine for tests and first runs; set a real SECRET_KEY in backend/.env.
        secret = "wexlo-dev-only-secret"
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
