"""Verschlüsselt eine Mitteilung so, dass nur das iPhone sie lesen kann.

X25519 mit einem Einmalschlüssel je Mitteilung, HKDF-SHA256, ChaCha20-Poly1305. Den privaten Schlüssel hat
allein das iPhone. Das Format steht in PROTOKOLL.md.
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

ZWECK = b"atrium-push-v1"
#: Aufgefüllt wird auf Vielfache davon – die Länge verrät so nicht, was drinsteht
STUFE = 256
#: Apple nimmt 4096 Byte je Push. 2560 Byte Klartext werden mit Schlüssel und Prüfsumme 3480 Zeichen Base64.
HOECHSTENS = 2560

_TOKEN = re.compile(r"a1\.([A-Za-z0-9_-]{16,64})\.([A-Za-z0-9_-]{43})")


class Ungueltig(ValueError):
    """Die Anmeldung des iPhones oder die Mitteilung ist nicht zu gebrauchen"""


def token_lesen(token):
    """„a1.<kennung>.<öffentlicher Schlüssel>“ → Kennung beim Dienst, Schlüssel des iPhones"""
    treffer = _TOKEN.fullmatch(token) if isinstance(token, str) else None
    if not treffer:
        raise Ungueltig("Anmeldung ohne Schlüssel – bitte in Atrium neu für Mitteilungen anmelden")
    return treffer[1], base64.urlsafe_b64decode(treffer[2] + "=")


def _json(inhalt):
    return json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")).encode()


def packen(meldung):
    """Titel, Text und Beilagen als JSON, passend für Apple gekürzt und aufgefüllt.

    Ist es zu viel, fallen erst unbekannte Beilagen weg, dann wird der Text gekürzt: Er ist die Mitteilung.
    """
    inhalt = {k: meldung[k] for k in ("title", "message", "data") if meldung.get(k) not in (None, "", {})}
    inhalt["message"] = str(inhalt.get("message", ""))
    roh = _json(inhalt)
    if len(roh) > HOECHSTENS and isinstance(inhalt.get("data"), dict):
        wichtig = ("subtitle", "group", "tag", "url", "push")
        inhalt["data"] = {k: v for k, v in inhalt["data"].items() if k in wichtig and len(_json(v)) <= 400}
        roh = _json(inhalt)
    if len(roh) > HOECHSTENS and "title" in inhalt:
        inhalt["title"] = str(inhalt["title"])[:100]
        roh = _json(inhalt)
    if len(roh) > HOECHSTENS:
        text = inhalt["message"]
        unten, oben = 0, len(text)
        while unten < oben:  # längster Anfang, der noch passt
            mitte = (unten + oben + 1) // 2
            if len(_json({**inhalt, "message": text[:mitte] + "…"})) <= HOECHSTENS:
                unten = mitte
            else:
                oben = mitte - 1
        inhalt["message"] = text[:unten] + "…"
        roh = _json(inhalt)
    if len(roh) > HOECHSTENS:
        raise Ungueltig("Mitteilung zu groß")
    # JSON darf hinten Leerzeichen haben – das iPhone muss nichts abschneiden
    return roh.ljust(-(-len(roh) // STUFE) * STUFE)


def _ableiten(geheimnis, einmal, empfaenger):
    stoff = HKDF(algorithm=hashes.SHA256(), length=44, salt=einmal + empfaenger, info=ZWECK).derive(geheimnis)
    return stoff[:32], stoff[32:]


def verschluesseln(klartext, empfaenger, einmal=None):
    """Einmalschlüssel (32) ‖ Geheimtext ‖ Prüfsumme (16), als Base64. `einmal` nur für die Prüfungen."""
    einmal = einmal or X25519PrivateKey.generate()
    offen = einmal.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    try:
        geheimnis = einmal.exchange(X25519PublicKey.from_public_bytes(empfaenger))
    except ValueError as f:
        raise Ungueltig("Schlüssel des iPhones unbrauchbar") from f
    schluessel, nonce = _ableiten(geheimnis, offen, empfaenger)
    return base64.b64encode(offen + ChaCha20Poly1305(schluessel).encrypt(nonce, klartext, ZWECK)).decode()


def entschluesseln(geheim, privat):
    """Gegenstück auf dem iPhone – hier nur für die Prüfungen und als Vorlage"""
    roh = base64.b64decode(geheim)
    empfaenger = privat.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    schluessel, nonce = _ableiten(privat.exchange(X25519PublicKey.from_public_bytes(roh[:32])), roh[:32], empfaenger)
    return ChaCha20Poly1305(schluessel).decrypt(nonce, roh[32:], ZWECK)


def ersatzkennung(tag, empfaenger):
    """Gleicher `tag`, gleiche Kennung: So ersetzt Apple die alte Mitteilung, ohne den Namen des Tags zu erfahren"""
    return hmac.new(empfaenger, ZWECK + str(tag).encode(), hashlib.sha256).hexdigest()[:32]
