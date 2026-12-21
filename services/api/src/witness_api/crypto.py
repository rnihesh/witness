"""Encrypt tenant secrets at rest. Values are never logged or returned to any client."""

from cryptography.fernet import Fernet

from witness_api.settings import settings


def _f() -> Fernet:
    if not settings.secret_key:
        raise RuntimeError("WITNESS_SECRET_KEY is not set")
    return Fernet(settings.secret_key.encode())


def encrypt(value: str) -> str:
    return _f().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _f().decrypt(value.encode()).decode()
