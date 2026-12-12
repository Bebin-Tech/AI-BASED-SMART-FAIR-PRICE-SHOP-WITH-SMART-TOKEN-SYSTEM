import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from uuid import UUID

import requests
from pywebpush import WebPushException, webpush
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.models.engagement import RestockPushDevice

logger = logging.getLogger(__name__)


def public_key() -> str | None:
    if not os.getenv("WEB_PUSH_PRIVATE_KEY"):
        return None
    return os.getenv("WEB_PUSH_PUBLIC_KEY") or None


def allowed_endpoint(endpoint: str) -> bool:
    if not endpoint.isascii() or any(ord(char) <= 32 or ord(char) == 127 for char in endpoint):
        return False
    try:
        url = urlsplit(endpoint)
        if (url.scheme != "https" or url.port is not None or url.username is not None
                or url.password is not None or "#" in endpoint or "\\" in endpoint):
            return False
    except ValueError:
        return False
    host = url.hostname or ""
    if host == "fcm.googleapis.com":
        return url.path.startswith("/fcm/send/")
    if host == "updates.push.services.mozilla.com":
        return url.path.startswith("/wpush/")
    if host.endswith(".push.apple.com"):
        return len(url.path) > 1
    if host.endswith(".notify.windows.com"):
        return url.path.startswith("/w/")
    return False


class PushSession(requests.Session):
    def post(self, url, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().post(url, *args, **kwargs)


def send_device(device: RestockPushDevice, private_key: str) -> bool:
    """Return false only when the provider confirms the subscription expired."""
    if not allowed_endpoint(device.endpoint):
        return False
    message = ("உங்கள் இருப்பு அறிவிப்பைப் பார்க்க ஸ்மார்ட்ரேஷனைத் திறக்கவும்."
               if device.language == "ta" else "Open SmartRation to review your restock alert.")
    try:
        with PushSession() as session:
            webpush(
                subscription_info={"endpoint": device.endpoint, "keys": {"p256dh": device.p256dh, "auth": device.auth}},
                data=json.dumps({"title": "SmartRation", "body": message}), ttl=3600,
                vapid_private_key=private_key,
                vapid_claims={"sub": os.getenv("WEB_PUSH_SUBJECT", "https://smart-fair-price-shop.vercel.app")},
                requests_session=session, timeout=4,
            )
    except WebPushException as error:
        code = error.response.status_code if error.response is not None else None
        if code in {404, 410}:
            return False
        logger.warning("Restock push provider returned status %s", code)
    except (requests.RequestException, ValueError):
        logger.warning("Restock push delivery failed")
    return True


def send_restock_push(engine: Engine, recipients: tuple[UUID, ...]) -> None:
    private_key = os.getenv("WEB_PUSH_PRIVATE_KEY")
    if not private_key or not recipients:
        return
    with Session(engine) as db:
        devices = db.scalars(select(RestockPushDevice).where(RestockPushDevice.user_id.in_(recipients))).all()
    with ThreadPoolExecutor(max_workers=8) as pool:
        delivered = list(pool.map(lambda device: send_device(device, private_key), devices))
    with Session(engine) as db, db.begin():
        for device, retain in zip(devices, delivered, strict=True):
            if not retain:
                db.execute(delete(RestockPushDevice).where(
                    RestockPushDevice.endpoint == device.endpoint, RestockPushDevice.user_id == device.user_id,
                    RestockPushDevice.p256dh == device.p256dh, RestockPushDevice.auth == device.auth,
                ))
