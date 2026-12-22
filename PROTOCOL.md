# Protocol, version 1

## Flow

1. `sensor.atrium_push` in Home Assistant holds this app's address on the internal network (`push_url`) and the protocol
   version (`protocol`). `ready` is `true` while this app is running; when it stops, the sensor becomes `unavailable`.
2. Atrium creates an X25519 key pair on the iPhone and gets a device id from the relay. The relay never learns the public
   key.
3. Atrium registers as a mobile device through `POST /api/mobile_app/registrations`. `app_data` holds the `push_url` from
   step 1 and `push_token` = `a1.<device id>.<public key, Base64url without "=">`.
4. Home Assistant sends every notification to `push_url`. This app encrypts it and passes it on.

## To the relay

`POST /api/atrium/encrypted/<device id>`

| Field | Content |
|---|---|
| `version` | `1` |
| `kind` | `alert`, or `silent` to remove a notification that is already shown |
| `payload` | Base64 of: one-time key (32 bytes), ciphertext, tag (16 bytes) |
| `replaces` | only with a `tag`: id for replacing, used as `apns-collapse-id` |

Answer: 200, otherwise an error code with `{"error": "…"}`.

## Encryption

- Shared secret: X25519 of the one-time key and the iPhone's key
- HKDF-SHA256, 44 bytes, salt = public one-time key || the iPhone's public key, info = `atrium-push-v1`. The first 32
  bytes are the key, the last 12 the nonce.
- ChaCha20-Poly1305 with `atrium-push-v1` as additional data
- Plaintext: JSON with `title`, `message` and `data` as sent by Home Assistant, padded with spaces to a multiple of 256
  bytes, 2560 bytes at most
- `replaces`: HMAC-SHA256 over `atrium-push-v1` || `tag`, keyed with the iPhone's public key, first 32 hex characters

## Example

- Private key of the iPhone: 32 bytes `01`
- Private one-time key: 32 bytes `02`
- Plaintext, not padded: `{"message":"Hello"}`
- `payload`: `zo060cy2M+x7cMF4FKXHbs0CloUFDTRHRboFhw5YfVklVTuDmndI3OIZJLAe4oBG4ivgNkhFMjU67JPMC7abAUfI7g==`
- `replaces` for the tag `door`: `8e319e36ddaad473d826237307588bc5`
