from io import BytesIO
from uuid import UUID

import jwt
import qrcode
from fastapi import HTTPException, Request

from app.models.booking import BookingSlot, TokenBooking
from app.services.bookings import utc

ISSUER = "smart-fair-price-shop"
AUDIENCE = "ration-token-check-in"


def qr_key(request: Request) -> str:
    secret = request.app.state.settings.token_qr_key
    if len(secret.encode()) < 32:
        raise HTTPException(503, "QR signing is not configured")
    return secret


def qr_png(key: str, booking: TokenBooking, slot: BookingSlot) -> bytes:
    code = jwt.encode(
        {"sub": str(booking.id), "iss": ISSUER, "aud": AUDIENCE, "exp": utc(slot.ends_at)},
        key, algorithm="HS256",
    )
    image = qrcode.make(code)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def token_id_from_qr(key: str, code: str) -> UUID:
    try:
        claims = jwt.decode(
            code, key, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
            options={"require": ["sub", "exp"]},
        )
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(400, "QR code is invalid or expired") from None
