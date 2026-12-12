from base64 import urlsafe_b64encode

from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from requests import Response

from app.models.engagement import RestockPushDevice
from app.services.web_push import PushSession, allowed_endpoint, send_device


def encode(value):
    return urlsafe_b64encode(value).decode().rstrip("=")


def test_push_transport_encrypts_payload_and_prunes_gone_device(monkeypatch):
    receiver = generate_private_key(SECP256R1()).public_key()
    private_key = generate_private_key(SECP256R1()).private_numbers().private_value.to_bytes(32, "big")
    device = RestockPushDevice(endpoint="https://fcm.googleapis.com/fcm/send/fixture",
                               p256dh=encode(receiver.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)),
                               auth=encode(b"a" * 16), language="en")
    requests = []

    def post(session, url, **kwargs):
        requests.append(kwargs)
        response = Response()
        response.status_code = 410
        return response

    monkeypatch.setattr(PushSession, "post", post)
    assert send_device(device, encode(private_key)) is False
    assert requests[0]["headers"]["content-encoding"] == "aes128gcm"
    assert requests[0]["headers"]["Authorization"].startswith("vapid")
    assert b"Open SmartRation" not in requests[0]["data"]


def test_only_https_provider_endpoints_are_accepted():
    assert allowed_endpoint("https://web.push.apple.com/Qfixture")
    assert allowed_endpoint("https://updates.push.services.mozilla.com/wpush/v2/fixture")
    assert not allowed_endpoint("http://fcm.googleapis.com/fcm/send/fixture")
    assert not allowed_endpoint("https://fcm.googleapis.com.evil.example/fcm/send/fixture")
    assert not allowed_endpoint("https://fcm.googleapis.com:444/fcm/send/fixture")
    assert not allowed_endpoint("https://user@web.push.apple.com/Qfixture")
