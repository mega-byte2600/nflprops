"""Snapshot signing (ADR-0002): Ed25519 public-key signatures over the exact payload bytes.

Why not HMAC: a shared secret embedded in the iPhone app can be extracted, and whoever holds
it can forge snapshots the app accepts. With Ed25519 the server holds the private key and the
app embeds only the PUBLIC key, which is harmless if extracted.

Envelope (one JSON object):
    {"alg": "Ed25519", "key_id": "<16 hex>", "payload_b64": "<base64 of payload JSON bytes>",
     "sig_b64": "<base64 signature over those exact bytes>"}
A verifier checks the signature over base64-decode(payload_b64) BEFORE parsing it, so nothing
is ever re-serialised (the canonicalisation mismatch in the old Swift client is gone).

Fail closed: with no signing key the server refuses to produce a snapshot, unless the caller
explicitly asks for unsigned development mode (`unsigned_envelope`, `"unsigned": true`), which
no release build accepts.

Key material: the private key is a base64 raw 32-byte Ed25519 seed held in an environment
variable (default PROPDESK_SIGNING_KEY) or a CI secret. It is never logged, printed or
committed. `python ios/backend/signing.py public-key` prints only the PUBLIC key for the app.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from collections.abc import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ALG = "Ed25519"
DEFAULT_KEY_ENV = "PROPDESK_SIGNING_KEY"


class SigningError(Exception):
    """Raised when a snapshot cannot be signed or verified. Callers fail closed."""


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def public_raw(key: Ed25519PrivateKey | Ed25519PublicKey) -> bytes:
    pub = key.public_key() if isinstance(key, Ed25519PrivateKey) else key
    return pub.public_bytes(Encoding.Raw, PublicFormat.Raw)


def key_id(key: Ed25519PrivateKey | Ed25519PublicKey) -> str:
    """Short, stable identifier of a key pair: first 16 hex of SHA-256(public key)."""
    return hashlib.sha256(public_raw(key)).hexdigest()[:16]


def load_private_key(env: str = DEFAULT_KEY_ENV) -> Ed25519PrivateKey | None:
    """Private key from the environment, or None. Never prints or logs the value."""
    raw = os.environ.get(env, "").strip()
    if not raw:
        return None
    try:
        seed = base64.b64decode(raw, validate=True)
        if len(seed) != 32:
            raise ValueError("an Ed25519 seed is 32 bytes")
        return Ed25519PrivateKey.from_private_bytes(seed)
    except Exception as exc:  # noqa: BLE001 - never echo the key material
        raise SigningError(f"{env} is set but is not a base64 32-byte Ed25519 seed "
                           f"({type(exc).__name__})") from None


def payload_bytes(payload: Mapping) -> bytes:
    """The bytes that get signed. Fixed once here; verifiers never rebuild them."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sign_envelope(payload: Mapping, key: Ed25519PrivateKey) -> dict:
    body = payload_bytes(payload)
    return {"alg": ALG, "key_id": key_id(key), "payload_b64": _b64(body),
            "sig_b64": _b64(key.sign(body))}


def unsigned_envelope(payload: Mapping) -> dict:
    """Explicit development mode only. Release clients reject it."""
    return {"alg": None, "key_id": None, "payload_b64": _b64(payload_bytes(payload)),
            "sig_b64": None, "unsigned": True}


def verify_envelope(env: Mapping, trusted: Mapping[str, bytes]) -> dict:
    """Verify, then parse. `trusted` maps key_id -> raw 32-byte public key.

    Returns the payload dict, or raises SigningError (unsigned, unknown key, bad signature,
    malformed). The payload is parsed only after the signature over its bytes verifies.
    """
    if env.get("unsigned") or not env.get("sig_b64"):
        raise SigningError("UNSIGNED")
    if env.get("alg") != ALG:
        raise SigningError("UNSUPPORTED_ALG")
    pub = trusted.get(env.get("key_id") or "")
    if pub is None:
        raise SigningError("UNKNOWN_KEY_ID")
    try:
        body = base64.b64decode(env["payload_b64"], validate=True)
        sig = base64.b64decode(env["sig_b64"], validate=True)
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, body)
    except InvalidSignature:
        raise SigningError("BAD_SIGNATURE") from None
    except Exception as exc:  # noqa: BLE001
        raise SigningError(f"MALFORMED:{type(exc).__name__}") from None
    return json.loads(body.decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["public-key"]:
        env = argv[1] if len(argv) > 1 else DEFAULT_KEY_ENV
        key = load_private_key(env)
        if key is None:
            print(f"{env} is not set", file=sys.stderr)
            return 2
        print(f"key_id={key_id(key)} public_key_b64={_b64(public_raw(key))}")
        return 0
    print("usage: signing.py public-key [ENV_NAME]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
