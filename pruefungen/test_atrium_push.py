"""Aufruf: python -m pytest -q pruefungen"""
import base64
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "atrium_push" / "app"))
import atrium_push  # noqa: E402
import verschluesselung as v  # noqa: E402

KENNUNG = "abcdefghijklmnopqrstuvwx"


@pytest.fixture
def iphone():
    privat = X25519PrivateKey.generate()
    offen = privat.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return privat, offen, f"a1.{KENNUNG}.{base64.urlsafe_b64encode(offen).decode().rstrip('=')}"


def lesen(geheim, privat):
    return json.loads(v.entschluesseln(geheim, privat))


def test_nur_das_iphone_liest_mit(iphone):
    privat, _, token = iphone
    kennung, aus = atrium_push.umschlag({"title": "Tür", "message": "Haustür steht offen", "push_token": token,
                                         "data": {"tag": "tuer"}, "registration_info": {"webhook_id": "streng geheim"}})
    assert kennung == KENNUNG
    assert lesen(aus["geheim"], privat) == {"title": "Tür", "message": "Haustür steht offen", "data": {"tag": "tuer"}}
    offen = json.dumps(aus) + base64.b64decode(aus["geheim"]).decode("latin-1")
    assert not any(w in offen for w in ("Haust", "tuer", "webhook", "geheim ist"))
    with pytest.raises(InvalidTag):
        v.entschluesseln(aus["geheim"], X25519PrivateKey.generate())


def test_veraenderter_geheimtext_faellt_auf(iphone):
    privat, offen, _ = iphone
    roh = bytearray(base64.b64decode(v.verschluesseln(b"{}", offen)))
    roh[40] ^= 1
    with pytest.raises(InvalidTag):
        v.entschluesseln(base64.b64encode(bytes(roh)).decode(), privat)


def test_festes_beispiel():
    """Dieselben Werte stehen in PROTOKOLL.md – daran prüft sich die Gegenseite in Swift"""
    privat, einmal = (X25519PrivateKey.from_private_bytes(bytes([n]) * 32) for n in (1, 2))
    offen = privat.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    geheim = v.verschluesseln(b'{"message":"Hallo"}', offen, einmal)
    assert geheim in (Path(__file__).resolve().parent.parent / "PROTOKOLL.md").read_text(encoding="utf-8")
    assert v.entschluesseln(geheim, privat) == b'{"message":"Hallo"}'


@pytest.mark.parametrize("meldung", [
    {"message": "ü" * 9000}, {"message": "🐴\"\n" * 4000, "title": "T" * 5000},
    {"message": "Kurz", "data": {"klotz": "x" * 9000, "tag": "a", "url": "atrium://raum/flur"}},
    {"message": "x" * 9000, "data": {k: "y" * 390 for k in ("subtitle", "group", "tag", "url", "push")}},
])
def test_passt_immer_durch_apple(iphone, meldung):
    privat, _, token = iphone
    _, aus = atrium_push.umschlag({**meldung, "push_token": token})
    apple = {"aps": {"alert": {"title": "Atrium", "body": "Neue Mitteilung"}, "sound": "default", "mutable-content": 1},
             "fassung": 1, "geheim": aus["geheim"]}
    assert len(json.dumps(apple).encode()) <= 4096
    klar = lesen(aus["geheim"], privat)
    assert klar["message"]
    if "klotz" in meldung.get("data", {}):
        assert klar == {"message": "Kurz", "data": {"tag": "a", "url": "atrium://raum/flur"}}


def test_laenge_verraet_wenig(iphone):
    _, _, token = iphone
    laengen = {len(atrium_push.umschlag({"message": m, "push_token": token})[1]["geheim"]) for m in ("Ja", "Nein, noch nicht")}
    assert len(laengen) == 1


def test_wegnehmen_und_fremde_befehle(iphone):
    privat, _, token = iphone
    _, aus = atrium_push.umschlag({"message": "clear_notification", "data": {"tag": "tuer"}, "push_token": token})
    assert aus["art"] == "still" and "ersetzt" not in aus
    assert lesen(aus["geheim"], privat)["data"] == {"tag": "tuer"}
    for text in ("clear_notification", "request_location_update", "command_volume", ""):
        assert atrium_push.umschlag({"message": text, "push_token": token})[1] is None


@pytest.mark.parametrize("token", [None, 5, "", KENNUNG, f"a1.{KENNUNG}", f"a1.../../x.{'A' * 43}", f"a1.{KENNUNG}.{'A' * 43}"])
def test_ohne_brauchbaren_schluessel_geht_nichts_raus(token):
    with pytest.raises(v.Ungueltig):
        atrium_push.umschlag({"message": "Hallo", "push_token": token})


def test_durch_die_ganze_kette(iphone, monkeypatch):
    privat, _, token = iphone
    angekommen, status = [], [200]

    class Dienst(BaseHTTPRequestHandler):
        def do_POST(self):
            angekommen.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(status[0]); self.end_headers(); self.wfile.write(b'{"grund":"Tagesgrenze erreicht"}')

        def log_message(self, *_): pass

    server = [ThreadingHTTPServer(("127.0.0.1", 0), k) for k in (Dienst, atrium_push.Annahme)]
    for s in server: threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(atrium_push, "DIENST", f"http://127.0.0.1:{server[0].server_port}")

    def schicken(roh):
        a = urllib.request.Request(f"http://127.0.0.1:{server[1].server_port}/push", data=roh, method="POST")
        try:
            with urllib.request.urlopen(a) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as f: return f.code, json.loads(f.read())

    meldung = json.dumps({"message": "Wäsche fertig", "push_token": token}).encode()
    assert schicken(meldung) == (201, {})
    pfad, roh = angekommen[0]
    assert pfad == f"/api/atrium/push-verschluesselt/{KENNUNG}"
    assert b"sche fertig" not in roh and lesen(json.loads(roh)["geheim"], privat) == {"message": "Wäsche fertig"}
    status[0] = 429
    assert schicken(meldung) == (429, {"message": "Push-Dienst antwortet mit 429: Tagesgrenze erreicht"})
    anzahl = len(angekommen)
    assert schicken(b"kein json")[0] == 400 and schicken(b'{"message":"offen","push_token":"alt"}')[0] == 400
    assert len(angekommen) == anzahl, "Ohne Schlüssel darf nichts den Haushalt verlassen"
    for s in server: s.shutdown()
