"""End to end with a real Home Assistant: register an iPhone, call notify, decrypt what reaches the relay.

Run by .github/workflows/test.yml. Expects Home Assistant on port 8123 and Atrium Push on port 8099, which passes on to
port 8098 (the pretend relay in this script).
"""
import base64
import json
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "atrium_push" / "app"))
from encryption import decrypt  # noqa: E402

HOME, CLIENT = "http://127.0.0.1:8123", "http://127.0.0.1:8123/"
arrived = []


class Relay(BaseHTTPRequestHandler):
    def do_POST(self):
        arrived.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


def call(path, content=None, token=None, form=False):
    raw = None if content is None else (urllib.parse.urlencode(content) if form else json.dumps(content)).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(HOME + path, data=raw, headers=headers), timeout=30) as r:
        return json.loads(r.read() or "null")


threading.Thread(target=HTTPServer(("0.0.0.0", 8098), Relay).serve_forever, daemon=True).start()
for _ in range(90):
    try:
        call("/api/onboarding")
        break
    except OSError:
        time.sleep(2)

code = call("/api/onboarding/users", {"client_id": CLIENT, "name": "Test", "username": "test", "password": "test-1234",
                                      "language": "en"})["auth_code"]
token = call("/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": CLIENT}, form=True)["access_token"]
for _ in range(60):  # right after onboarding, Home Assistant is still loading its integrations
    if "mobile_app" in call("/api/config", token=token)["components"]:
        break
    time.sleep(1)
private = X25519PrivateKey.generate()
public = base64.urlsafe_b64encode(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode().rstrip("=")
webhook = call("/api/mobile_app/registrations", {
    "device_id": "test", "app_id": "atrium", "app_name": "Atrium", "app_version": "1", "device_name": "Atrium Test",
    "manufacturer": "Apple", "model": "iPhone", "os_name": "iOS", "os_version": "18", "supports_encryption": False,
    "app_data": {"push_websocket_channel": True}}, token)["webhook_id"]
updated = call(f"/api/webhook/{webhook}", {"type": "update_registration", "data": {
    "app_version": "1", "device_name": "Atrium Test", "manufacturer": "Apple", "model": "iPhone", "os_version": "18",
    "app_data": {"push_websocket_channel": True, "push_url": "http://127.0.0.1:8099/push",
                 "push_token": f"a1.abcdefghijklmnopqrstuvwx.{public}"}}})
assert updated.get("device_name") == "Atrium Test", updated
for _ in range(30):
    if any(s["domain"] == "notify" and "mobile_app_atrium_test" in s["services"] for s in call("/api/services", token=token)):
        break
    time.sleep(1)
call("/api/services/notify/mobile_app_atrium_test", {"title": "Door", "message": "Front door is open",
                                                     "data": {"tag": "door"}}, token)
for _ in range(20):
    if arrived:
        break
    time.sleep(0.5)
assert arrived, "Nothing reached the relay"
assert "Front" not in json.dumps(arrived)
assert json.loads(decrypt(arrived[0]["payload"], private)) == {"title": "Door", "message": "Front door is open",
                                                               "data": {"tag": "door"}}
print("Home Assistant -> Atrium Push -> relay: encrypted, and only the iPhone's key opens it")
