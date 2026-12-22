# Protokoll, Fassung 1

## Ablauf

1. `sensor.atrium_push` in Home Assistant nennt unter `push_url` die Adresse dieser App im internen Netz und unter
   `protokoll` die Fassung.
2. Atrium erzeugt auf dem iPhone ein X25519-Schlüsselpaar und holt sich beim Push-Dienst eine Kennung. Der Dienst
   erfährt den öffentlichen Schlüssel nicht.
3. Atrium meldet sich über `POST /api/mobile_app/registrations` als Mobilgerät an. In `app_data` stehen `push_url` aus
   Schritt 1 und `push_token` = `a1.<Kennung>.<öffentlicher Schlüssel, Base64url ohne „=“>`.
4. Home Assistant schickt jede Mitteilung an `push_url`. Diese App verschlüsselt sie und gibt sie weiter.

## An den Push-Dienst

`POST /api/atrium/push-verschluesselt/<Kennung>`

| Feld | Inhalt |
|---|---|
| `fassung` | `1` |
| `art` | `meldung` oder `still` (nimmt eine gezeigte Mitteilung weg) |
| `geheim` | Base64 von: Einmalschlüssel (32 Byte), Geheimtext, Prüfsumme (16 Byte) |
| `ersetzt` | nur mit `tag`: Kennung zum Ersetzen, für `apns-collapse-id` |

Antwort: 200, sonst ein Fehlercode mit `{"grund": "…"}`.

## Verschlüsselung

- Geheimnis: X25519 aus Einmalschlüssel und Schlüssel des iPhones
- HKDF-SHA256, 44 Byte, Salz = öffentlicher Einmalschlüssel ‖ öffentlicher Schlüssel des iPhones, Info =
  `atrium-push-v1`. Die ersten 32 Byte sind der Schlüssel, die letzten 12 die Nonce.
- ChaCha20-Poly1305 mit `atrium-push-v1` als Zusatzdaten
- Klartext: JSON mit `title`, `message`, `data` wie von Home Assistant, mit Leerzeichen auf Vielfache von 256 Byte
  aufgefüllt, höchstens 2560 Byte
- `ersetzt`: HMAC-SHA256 über `atrium-push-v1` ‖ `tag` mit dem öffentlichen Schlüssel des iPhones, die ersten 32
  Hex-Zeichen

## Beispiel zum Nachrechnen

- Privater Schlüssel des iPhones: 32 Byte `01`
- Privater Einmalschlüssel: 32 Byte `02`
- Klartext, nicht aufgefüllt: `{"message":"Hallo"}`
- `geheim`: `zo060cy2M+x7cMF4FKXHbs0CloUFDTRHRboFhw5YfVklVTuDmndI3OIZJLAe5oBG4ivgYcp8UDhqTH6Da0Llv2i/Lg==`
