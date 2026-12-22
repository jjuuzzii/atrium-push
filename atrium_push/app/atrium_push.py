"""Atrium Push: nimmt Mitteilungen von Home Assistant an und gibt sie verschlüsselt weiter.

Atrium meldet das iPhone in Home Assistant als Mobilgerät an und nennt diese App als Ziel (`push_url`). Home
Assistant schickt jede Mitteilung an `notify.mobile_app_…` dann hierher statt ins Internet. Hier wird sie für das
iPhone verschlüsselt; erst danach geht sie an den Push-Dienst von Atrium und weiter an Apple.

Gespeichert wird nichts, auch kein Text im Protokoll.
"""
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from verschluesselung import Ungueltig, ersatzkennung, packen, token_lesen, verschluesseln

VERSION = os.environ.get("ATRIUM_PUSH_VERSION", "entwicklung")
DIENST = os.environ.get("ATRIUM_PUSH_DIENST", "https://api.meinepferde.app")
KERN = "http://supervisor/core/api"
PORT = 8099
GROESSTE_ANFRAGE = 256 * 1024
#: Befehle an die offizielle App, mit denen Atrium nichts anfangen kann
FREMDE_BEFEHLE = {"request_location_update", "clear_badge", "update_sensors", "update_widgets", "update_complications"}


def log(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


def umschlag(meldung):
    """Aus der Mitteilung von Home Assistant: Kennung und was der Dienst bekommt. None: nichts zu schicken."""
    kennung, empfaenger = token_lesen(meldung.get("push_token"))
    text = str(meldung.get("message") or "")
    daten = meldung.get("data") if isinstance(meldung.get("data"), dict) else {}
    tag = daten.get("tag")
    still = text == "clear_notification"
    if not text or text in FREMDE_BEFEHLE or text.startswith("command_") or (still and not tag):
        return kennung, None
    aus = {"fassung": 1, "art": "still" if still else "meldung",
           "geheim": verschluesseln(packen({**meldung, "data": daten}), empfaenger)}
    if tag and not still:
        aus["ersetzt"] = ersatzkennung(tag, empfaenger)
    return kennung, aus


def weitergeben(kennung, inhalt):
    """An den Push-Dienst. Gibt (Status für Home Assistant, Fehlertext) zurück."""
    anfrage = urllib.request.Request(
        f"{DIENST}/api/atrium/push-verschluesselt/{kennung}", data=json.dumps(inhalt).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": f"Atrium-Push/{VERSION}"})
    try:
        with urllib.request.urlopen(anfrage, timeout=8):
            return 201, ""
    except urllib.error.HTTPError as f:
        try:
            grund = str(json.loads(f.read(4096)).get("grund") or "")
        except (ValueError, AttributeError):
            grund = ""
        return (429 if f.code == 429 else 502), f"Push-Dienst antwortet mit {f.code}" + (f": {grund}" if grund else "")
    except OSError:
        return 502, "Push-Dienst nicht erreichbar"


class Annahme(BaseHTTPRequestHandler):
    timeout = 15

    def _antwort(self, status, inhalt):
        roh = json.dumps(inhalt, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def do_GET(self):
        self._antwort(*((200, {"version": VERSION}) if self.path == "/" else (404, {"message": "Unbekannte Adresse"})))

    def do_POST(self):
        if self.path != "/push":
            return self._antwort(404, {"message": "Unbekannte Adresse"})
        try:
            laenge = int(self.headers.get("Content-Length") or 0)
            if not 0 < laenge <= GROESSTE_ANFRAGE:
                raise Ungueltig("Mitteilung leer oder zu groß")
            meldung = json.loads(self.rfile.read(laenge))
            if not isinstance(meldung, dict):
                raise Ungueltig("Keine Mitteilung")
            kennung, inhalt = umschlag(meldung)
        except Ungueltig as f:
            log(f"Abgelehnt: {f}")
            return self._antwort(400, {"message": str(f)})
        except ValueError:
            return self._antwort(400, {"message": "Kein gültiges JSON"})
        if inhalt is None:
            return self._antwort(201, {})
        status, fehler = weitergeben(kennung, inhalt)
        log(fehler or "Mitteilung verschlüsselt weitergegeben")
        return self._antwort(status, {"message": fehler} if fehler else {})

    def log_message(self, *_):
        pass


def bereit_melden():
    """sensor.atrium_push: Daran erkennt Atrium, dass diese App läuft, und liest die Adresse für die Anmeldung ab"""
    inhalt = json.dumps({"state": VERSION, "attributes": {
        "friendly_name": "Atrium Push", "icon": "mdi:cellphone-lock", "protokoll": 1,
        "push_url": f"http://{socket.gethostname()}:{PORT}/push"}}).encode()
    anfrage = urllib.request.Request(f"{KERN}/states/sensor.atrium_push", data=inhalt, method="POST", headers={
        "Authorization": f"Bearer {os.environ.get('SUPERVISOR_TOKEN', '')}", "Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=10):
        pass


def bereit_halten():
    """Home Assistant vergisst den Sensor bei jedem Neustart – deshalb jede Minute von Neuem"""
    stand = None
    while True:
        try:
            bereit_melden()
            neu = "Bereit – Atrium findet diese App jetzt in Home Assistant"
        except OSError as f:
            neu = f"Home Assistant noch nicht erreichbar ({f})"
        if neu != stand:
            log(neu)
            stand = neu
        time.sleep(60)


if __name__ == "__main__":
    log(f"Atrium Push {VERSION}")
    threading.Thread(target=bereit_halten, daemon=True).start()
    ThreadingHTTPServer(("", PORT), Annahme).serve_forever()
