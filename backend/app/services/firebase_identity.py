import os
from threading import Lock

import firebase_admin
from firebase_admin import auth, exceptions
from google.auth.exceptions import DefaultCredentialsError


class PhoneProviderUnavailable(Exception):
    pass


class PhoneIdentityRejected(Exception):
    pass


firebase_lock = Lock()


def verify_phone_identity(project_id: str, id_token: str) -> tuple[str, str]:
    if not project_id or os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        raise PhoneProviderUnavailable

    name = f"phone-identity:{project_id}"
    with firebase_lock:
        try:
            app = firebase_admin.get_app(name)
        except ValueError:
            app = firebase_admin.initialize_app(options={"projectId": project_id}, name=name)

    try:
        claims = auth.verify_id_token(id_token, app=app, check_revoked=True)
    except auth.CertificateFetchError as error:
        raise PhoneProviderUnavailable from error
    except (auth.InvalidIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError) as error:
        raise PhoneIdentityRejected from error
    except (exceptions.FirebaseError, DefaultCredentialsError) as error:
        raise PhoneProviderUnavailable from error

    uid = claims.get("uid")
    phone = claims.get("phone_number")
    provider = claims.get("firebase", {}).get("sign_in_provider")
    if provider != "phone" or not isinstance(uid, str) or not 1 <= len(uid) <= 128:
        raise PhoneIdentityRejected
    if not isinstance(phone, str) or not phone.startswith("+") or not phone[1:].isascii() or not phone[1:].isdigit() or len(phone) > 16:
        raise PhoneIdentityRejected
    return uid, phone
