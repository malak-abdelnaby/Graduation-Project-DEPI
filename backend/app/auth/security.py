"""Password hashing and session-token helpers.

Passwords: argon2id, the winner of the Password Hashing Competition. It's deliberately
slow and memory-hungry, so guessing passwords from a stolen database is expensive.

Session tokens: 32 random bytes from the OS's secure random generator. The browser
keeps the token; the database keeps only its SHA-256 hash.
"""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # library defaults follow the RFC 9106 recommendations

# A valid hash to verify against when an email is unknown, so "no such user" takes
# as long as "wrong password" and response timing doesn't reveal which emails exist.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
