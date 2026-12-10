from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ACCESS_SECONDS = 900
REFRESH_SECONDS = 7 * 24 * 60 * 60
ISSUER = "smart-fair-price-shop"
AUDIENCE = "smart-fair-price-shop-api"
passwords = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
dummy_hash = passwords.hash(token_urlsafe(32))


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return passwords.verify(password_hash or dummy_hash, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(key: str, user_id: str, session_id: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": user_id, "sid": session_id, "iss": ISSUER, "aud": AUDIENCE,
         "iat": now, "exp": now + timedelta(seconds=ACCESS_SECONDS)},
        key, algorithm="HS256",
    )


def read_access_token(key: str, token: str) -> dict:
    return jwt.decode(
        token, key, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
        options={"require": ["sub", "sid", "iat", "exp"]},
    )


def digest_refresh(token: str) -> str:
    return sha256(token.encode()).hexdigest()
