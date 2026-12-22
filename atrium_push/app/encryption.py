"""Encrypts a notification so that only the iPhone can read it.

X25519 with a one-time key per notification, HKDF-SHA256, ChaCha20-Poly1305. Only the iPhone has the private key.
The format is described in PROTOCOL.md.
"""
import base64
import hashlib
import hmac
import json
import re

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PURPOSE = b"atrium-push-v1"
#: Messages are padded to multiples of this, so their length says little about their content
STEP = 256
#: Apple accepts 4096 bytes per push. 2560 bytes of plaintext become 3480 characters of Base64.
MAXIMUM = 2560

_TOKEN = re.compile(r"a1\.([A-Za-z0-9_-]{16,64})\.([A-Za-z0-9_-]{43})")


class Invalid(ValueError):
    """The iPhone's registration or the notification is unusable"""


def read_token(token):
    """"a1.<device id>.<public key>" -> device id at the relay, public key of the iPhone"""
    match = _TOKEN.fullmatch(token) if isinstance(token, str) else None
    if not match:
        raise Invalid("Registration without a key - please turn notifications in Atrium off and on again")
    return match[1], base64.urlsafe_b64decode(match[2] + "=")


def _json(content):
    return json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()


def pack(notification):
    """Title, message and data as JSON, shortened to what Apple accepts and padded.

    If it is too much, unknown data goes first, then the message is shortened: it is what matters.
    """
    content = {k: notification[k] for k in ("title", "message", "data") if notification.get(k) not in (None, "", {})}
    content["message"] = str(content.get("message", ""))
    raw = _json(content)
    if len(raw) > MAXIMUM and isinstance(content.get("data"), dict):
        known = ("subtitle", "group", "tag", "url", "push")
        content["data"] = {k: v for k, v in content["data"].items() if k in known and len(_json(v)) <= 400}
        raw = _json(content)
    if len(raw) > MAXIMUM and "title" in content:
        content["title"] = str(content["title"])[:100]
        raw = _json(content)
    if len(raw) > MAXIMUM:
        text = content["message"]
        low, high = 0, len(text)
        while low < high:  # longest beginning that still fits
            middle = (low + high + 1) // 2
            if len(_json({**content, "message": text[:middle] + "…"})) <= MAXIMUM:
                low = middle
            else:
                high = middle - 1
        content["message"] = text[:low] + "…"
        raw = _json(content)
    if len(raw) > MAXIMUM:
        raise Invalid("Notification too large")
    # JSON allows trailing spaces, so the iPhone has nothing to strip
    return raw.ljust(-(-len(raw) // STEP) * STEP)


def _derive(secret, one_time, recipient):
    material = HKDF(algorithm=hashes.SHA256(), length=44, salt=one_time + recipient, info=PURPOSE).derive(secret)
    return material[:32], material[32:]


def encrypt(plaintext, recipient, one_time=None):
    """One-time key (32) || ciphertext || tag (16), as Base64. `one_time` is only for the tests."""
    one_time = one_time or X25519PrivateKey.generate()
    public = one_time.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    try:
        secret = one_time.exchange(X25519PublicKey.from_public_bytes(recipient))
    except ValueError as error:
        raise Invalid("The iPhone's key is unusable") from error
    key, nonce = _derive(secret, public, recipient)
    return base64.b64encode(public + ChaCha20Poly1305(key).encrypt(nonce, plaintext, PURPOSE)).decode()


def decrypt(payload, private):
    """What the iPhone does - here only for the tests and as a reference"""
    raw = base64.b64decode(payload)
    recipient = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    key, nonce = _derive(private.exchange(X25519PublicKey.from_public_bytes(raw[:32])), raw[:32], recipient)
    return ChaCha20Poly1305(key).decrypt(nonce, raw[32:], PURPOSE)


def replacement_id(tag, recipient):
    """Same `tag`, same id: Apple can replace the old notification without learning the tag"""
    return hmac.new(recipient, PURPOSE + str(tag).encode(), hashlib.sha256).hexdigest()[:32]
