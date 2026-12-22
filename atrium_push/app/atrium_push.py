"""Atrium Push: takes notifications from Home Assistant and passes them on encrypted.

Atrium registers the iPhone in Home Assistant as a mobile device and names this app as its target (`push_url`). Home
Assistant then sends every notification for `notify.mobile_app_...` here instead of to the internet. It is encrypted
for the iPhone first and only then goes to the Atrium push relay and on to Apple.

Nothing is stored, and no message text is written to the log.
"""
import json
import os
import signal
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from encryption import Invalid, encrypt, pack, read_token, replacement_id

VERSION = os.environ.get("ATRIUM_PUSH_VERSION", "dev")
RELAY = os.environ.get("ATRIUM_PUSH_RELAY", "https://api.meinepferde.app")
CORE = os.environ.get("ATRIUM_PUSH_CORE", "http://supervisor/core/api")
PORT = int(os.environ.get("ATRIUM_PUSH_PORT", "8099"))
LARGEST_REQUEST = 256 * 1024
#: Commands for the official companion app that mean nothing to Atrium
FOREIGN_COMMANDS = {"request_location_update", "clear_badge", "update_sensors", "update_widgets", "update_complications"}


def log(text):
    """With the date: the log often covers several days. The time zone comes from Home Assistant (TZ, tzdata)."""
    print(time.strftime("%Y-%m-%d %H:%M:%S"), text, flush=True)


def envelope(notification):
    """From Home Assistant's notification: device id and what the relay receives. None: nothing to send."""
    device, recipient = read_token(notification.get("push_token"))
    text = str(notification.get("message") or "")
    data = notification.get("data") if isinstance(notification.get("data"), dict) else {}
    tag = data.get("tag")
    silent = text == "clear_notification"
    if not text or text in FOREIGN_COMMANDS or text.startswith("command_") or (silent and not tag):
        return device, None
    result = {"version": 1, "kind": "silent" if silent else "alert",
              "payload": encrypt(pack({**notification, "data": data}), recipient)}
    if tag and not silent:
        result["replaces"] = replacement_id(tag, recipient)
    return device, result


def forward(device, content):
    """To the push relay. Returns (status for Home Assistant, error text)."""
    request = urllib.request.Request(
        f"{RELAY}/api/atrium/encrypted/{device}", data=json.dumps(content).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": f"Atrium-Push/{VERSION}"})
    try:
        with urllib.request.urlopen(request, timeout=8):
            return 201, ""
    except urllib.error.HTTPError as error:
        try:
            reason = str(json.loads(error.read(4096)).get("error") or "")
        except (ValueError, AttributeError):
            reason = ""
        return (429 if error.code == 429 else 502), f"Push relay answered {error.code}" + (f": {reason}" if reason else "")
    except OSError:
        return 502, "Push relay not reachable"


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def _answer(self, status, content):
        raw = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._answer(*((200, {"version": VERSION}) if self.path == "/" else (404, {"message": "Unknown address"})))

    def do_POST(self):
        if self.path != "/push":
            return self._answer(404, {"message": "Unknown address"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= LARGEST_REQUEST:
                raise Invalid("Notification empty or too large")
            notification = json.loads(self.rfile.read(length))
            if not isinstance(notification, dict):
                raise Invalid("Not a notification")
            device, content = envelope(notification)
        except Invalid as error:
            log(f"Rejected: {error}")
            return self._answer(400, {"message": str(error)})
        except ValueError:
            log("Rejected: Not valid JSON")
            return self._answer(400, {"message": "Not valid JSON"})
        if content is None:
            log("Command for the companion app, nothing to pass on")
            return self._answer(201, {})
        status, error = forward(device, content)
        log(error or "Notification encrypted and passed on")
        return self._answer(status, {"message": error} if error else {})

    def log_message(self, *_):
        pass


def announce(ready=True, timeout=10):
    """sensor.atrium_push tells Atrium whether this app is running and which address to register"""
    attributes = {"friendly_name": "Atrium Push", "icon": "mdi:cellphone-lock", "protocol": 1, "ready": ready}
    if ready:
        attributes["push_url"] = f"http://{socket.gethostname()}:{PORT}/push"
    content = json.dumps({"state": VERSION if ready else "unavailable", "attributes": attributes}).encode()
    request = urllib.request.Request(f"{CORE}/states/sensor.atrium_push", data=content, method="POST", headers={
        "Authorization": f"Bearer {os.environ.get('SUPERVISOR_TOKEN', '')}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout):
        pass


def stop(*_):
    """Home Assistant keeps the sensor after this app is gone, so say goodbye: stopped, updated or uninstalled"""
    try:
        announce(ready=False, timeout=3)
        log("Stopped")
    except OSError:
        pass
    os._exit(0)


def keep_announcing():
    """Home Assistant forgets the sensor on every restart, so it is announced again every minute"""
    last, explained = None, False
    while True:
        try:
            announce()
            state = "Ready - Atrium can now find this app in Home Assistant"
        except OSError as error:
            state = f"Home Assistant not reachable yet ({error})"
        if state != last:
            log(state)
            last = state
            if state.startswith("Ready") and not explained:
                # Without this an app that works and one that does nothing look the same
                log("Waiting for notifications. Each one sent while Atrium is closed adds a line here")
                explained = True
        time.sleep(60)


if __name__ == "__main__":
    log(f"Atrium Push {VERSION}")
    signal.signal(signal.SIGTERM, stop)
    threading.Thread(target=keep_announcing, daemon=True).start()
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
