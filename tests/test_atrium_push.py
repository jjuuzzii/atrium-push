"""Run with: python -m pytest -q tests"""
import base64
import json
import os
import socket
import subprocess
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "atrium_push" / "app"))
import atrium_push  # noqa: E402
import encryption as e  # noqa: E402

DEVICE = "abcdefghijklmnopqrstuvwx"


@pytest.fixture
def iphone():
    private = X25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return private, public, f"a1.{DEVICE}.{base64.urlsafe_b64encode(public).decode().rstrip('=')}"


def read(payload, private):
    return json.loads(e.decrypt(payload, private))


def test_only_the_iphone_can_read_it(iphone):
    private, _, token = iphone
    device, sent = atrium_push.envelope({"title": "Door", "message": "Front door is open", "push_token": token,
                                         "data": {"tag": "door"}, "registration_info": {"webhook_id": "top secret"}})
    assert device == DEVICE
    assert read(sent["payload"], private) == {"title": "Door", "message": "Front door is open", "data": {"tag": "door"}}
    visible = json.dumps(sent) + base64.b64decode(sent["payload"]).decode("latin-1")
    assert not any(w in visible for w in ("Front", "door", "webhook", "secret"))
    with pytest.raises(InvalidTag):
        e.decrypt(sent["payload"], X25519PrivateKey.generate())


def test_tampering_is_noticed(iphone):
    private, public, _ = iphone
    raw = bytearray(base64.b64decode(e.encrypt(b"{}", public)))
    raw[40] ^= 1
    with pytest.raises(InvalidTag):
        e.decrypt(base64.b64encode(bytes(raw)).decode(), private)


def test_example_in_protocol():
    private, one_time = (X25519PrivateKey.from_private_bytes(bytes([n]) * 32) for n in (1, 2))
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    payload = e.encrypt(b'{"message":"Hello"}', public, one_time)
    document = (ROOT / "PROTOCOL.md").read_text(encoding="utf-8")
    assert payload in document and e.replacement_id("door", public) in document
    assert e.decrypt(payload, private) == b'{"message":"Hello"}'


@pytest.mark.parametrize("notification", [
    {"message": "ü" * 9000}, {"message": "🐴\"\n" * 4000, "title": "T" * 5000},
    {"message": "Short", "data": {"blob": "x" * 9000, "tag": "a", "url": "atrium://raum/flur"}},
    {"message": "x" * 9000, "data": {k: "y" * 390 for k in ("subtitle", "group", "tag", "url", "push")}},
])
def test_always_fits_through_apple(iphone, notification):
    private, _, token = iphone
    _, sent = atrium_push.envelope({**notification, "push_token": token})
    apple = {"aps": {"alert": {"title": "Atrium", "loc-key": "Neue Mitteilung"}, "sound": "default",
                     "mutable-content": 1}, "version": 1, "payload": sent["payload"]}
    assert len(json.dumps(apple).encode()) <= 4096
    plain = read(sent["payload"], private)
    assert plain["message"]
    if "blob" in notification.get("data", {}):
        assert plain == {"message": "Short", "data": {"tag": "a", "url": "atrium://raum/flur"}}


def test_length_reveals_little(iphone):
    _, _, token = iphone
    lengths = {len(atrium_push.envelope({"message": m, "push_token": token})[1]["payload"]) for m in ("Yes", "No, not yet")}
    assert len(lengths) == 1


def test_clearing_and_foreign_commands(iphone):
    private, _, token = iphone
    _, sent = atrium_push.envelope({"message": "clear_notification", "data": {"tag": "door"}, "push_token": token})
    assert sent["kind"] == "silent" and "replaces" not in sent
    assert read(sent["payload"], private)["data"] == {"tag": "door"}
    for text in ("clear_notification", "request_location_update", "command_volume", ""):
        assert atrium_push.envelope({"message": text, "push_token": token})[1] is None


@pytest.mark.parametrize("token", [None, 5, "", DEVICE, f"a1.{DEVICE}", f"a1.../../x.{'A' * 43}", f"a1.{DEVICE}.{'A' * 43}"])
def test_nothing_leaves_without_a_usable_key(token):
    with pytest.raises(e.Invalid):
        atrium_push.envelope({"message": "Hello", "push_token": token})


def test_through_the_whole_chain(iphone, monkeypatch, capsys):
    private, _, token = iphone
    arrived, status = [], [200]

    class Relay(BaseHTTPRequestHandler):
        def do_POST(self):
            arrived.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(status[0])
            self.end_headers()
            self.wfile.write(b'{"error":"daily limit reached"}')

        def log_message(self, *_):
            pass

    servers = [ThreadingHTTPServer(("127.0.0.1", 0), k) for k in (Relay, atrium_push.Handler)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(atrium_push, "RELAY", f"http://127.0.0.1:{servers[0].server_port}")

    def send(raw):
        request = urllib.request.Request(f"http://127.0.0.1:{servers[1].server_port}/push", data=raw, method="POST")
        try:
            with urllib.request.urlopen(request) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    notification = json.dumps({"message": "Laundry done", "push_token": token}).encode()
    assert send(notification) == (201, {})
    path, raw = arrived[0]
    assert path == f"/api/atrium/encrypted/{DEVICE}"
    assert b"Laundry" not in raw and read(json.loads(raw)["payload"], private) == {"message": "Laundry done"}
    status[0] = 429
    assert send(notification) == (429, {"message": "Push relay answered 429: daily limit reached"})
    count = len(arrived)
    assert send(json.dumps({"message": "command_volume", "push_token": token}).encode()) == (201, {})
    assert send(b"not json")[0] == 400 and send(b'{"message":"open","push_token":"old"}')[0] == 400
    assert len(arrived) == count, "Without a key nothing may leave the home"
    log = capsys.readouterr().out
    assert [line.split(" ", 2)[2].split(" - ")[0] for line in log.splitlines()] == [
        "Notification encrypted and passed on", "Push relay answered 429: daily limit reached",
        "Command for the companion app, nothing to pass on", "Rejected: Not valid JSON", "Rejected: Registration without a key"]
    assert "Laundry" not in log and "volume" not in log
    for s in servers:
        s.shutdown()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM")
def test_says_goodbye_when_stopped():
    states = []

    class Core(BaseHTTPRequestHandler):
        def do_POST(self):
            states.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    core = ThreadingHTTPServer(("127.0.0.1", 0), Core)
    threading.Thread(target=core.serve_forever, daemon=True).start()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = subprocess.Popen([sys.executable, str(ROOT / "atrium_push" / "app" / "atrium_push.py")], env={
        **os.environ, "ATRIUM_PUSH_CORE": f"http://127.0.0.1:{core.server_port}", "ATRIUM_PUSH_PORT": str(port)},
        stdout=subprocess.PIPE, text=True)
    log = ""
    for line in app.stdout:
        log += line
        if "Waiting" in line:
            break
    app.terminate()
    log += app.stdout.read()
    assert app.wait(timeout=10) == 0
    assert log.count("Waiting for notifications") == 1 and log.index("Ready") < log.index("Waiting") < log.index("Stopped")
    first, last = states[0], states[-1]
    assert first[0] == "/states/sensor.atrium_push" and first[1]["attributes"]["ready"] is True
    assert first[1]["attributes"]["push_url"].endswith(f":{port}/push")
    assert last[1]["state"] == "unavailable" and last[1]["attributes"]["ready"] is False and "push_url" not in last[1]["attributes"]
    core.shutdown()
