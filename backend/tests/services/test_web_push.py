import base64
import os

import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.services import web_push as push


def encode(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def example():
    key = ec.generate_private_key(ec.SECP256R1())
    point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"endpoint": "https://fcm.googleapis.com/fcm/send/synthetic-test",
            "keys": {"auth": encode(os.urandom(16)), "p256dh": encode(point)}}


@pytest.mark.parametrize("endpoint", ["http://fcm.googleapis.com/fcm/send/test", "https://example.invalid/a/123456",
                                      "https://127.0.0.1/notify/test", "https://fcm.googleapis.com:8888/fcm/send/test",
                                      "https://push.apple.com.example.org/test/path"])
def test_accepts_only_known_https_push_services(endpoint):
    with pytest.raises(ValueError):
        push.validate_subscription({**example(), "endpoint": endpoint})


def test_vapid_encrypted_delivery_without_network(monkeypatch):
    sender = ec.generate_private_key(ec.SECP256R1())
    der = sender.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    monkeypatch.setenv("WEBPUSH_PRIVATE_KEY", encode(der))
    monkeypatch.setenv("WEBPUSH_SUBJECT", "https://example.invalid")
    push._signer.cache_clear()
    seen = []

    def provider(self, url, **kwargs):
        seen.append(kwargs)
        reply = requests.Response()
        reply.status_code = 201
        reply._content = b""
        return reply

    monkeypatch.setattr(requests.Session, "post", provider)
    try:
        assert push.public_key() == encode(sender.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
        assert push._send({"subscription": example()}, "monitor") == 201
        request, = seen
        assert request["allow_redirects"] is False
        headers = {k.lower(): v for k, v in request["headers"].items()}
        assert headers["authorization"].startswith("vapid ")
        assert headers["content-encoding"] == "aes128gcm"
        assert b"monitor" not in request["data"]
    finally:
        push._signer.cache_clear()


def test_independent_channels_and_partial_success(monkeypatch):
    monkeypatch.setattr(push, "deliver", lambda devices, kind: True)

    def offline():
        raise OSError("down")

    assert push.dispatch([{}], "alert", offline) == {"status": 1, "channels": "Web-Push"}
    monkeypatch.setattr(push, "deliver", lambda devices, kind: False)
    assert push.dispatch([{}], "alert", lambda: {"status": 1}) == {"status": 1, "channels": "Pushover"}
    assert push.dispatch([{}], "alert")["status"] == 0
