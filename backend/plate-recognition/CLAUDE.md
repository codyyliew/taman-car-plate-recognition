# plate-recognition

Runs on the gate computer (a laptop with a webcam for the PoC): reads plates from each gate's camera, decides by gate type and drives the gate.

## Flow

    camera (webcam | RTSP | file) ─> detect + OCR ─> vote per vehicle pass ─> normalise + match
        ─> rule for the gate type ─> open | alert | log ─> actuator (simulated | relay)
    registered plates: api ──(pull, ETag)──> local store ──> match      (no network in the decision path)
    every decision ─> local outbox ──(upload when online)──> api

- Owns the local copy of the registered list and the event outbox; the api owns the truth.

## Rules

- A low-confidence read or an ambiguous look-alike match never opens a gate.
- The exit gate only logs. Nothing here may block or delay RFID at the resident gate.
- Never log or print `DEVICE_KEY`. Never commit real snapshots.
- Not part of `docker-compose.yml`: it needs the host camera, so run it with `uv run python -m backend.main`.
