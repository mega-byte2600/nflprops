"""Tests for the iOS backend snapshot server (honest keyless prop pricing)."""

import pandas as pd

from ios.backend import snapshot_server as ss


def _small_stats(n=240, seed=0):
    import numpy as np
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(8):
        pid = f"P{i}"
        nm = f"WR{i}" if i < 6 else f"RB{i}"
        for g in range(n):
            # ~realistic receiving yards (gamma-ish) + some rushing rows
            rec = rng.gamma(2.0, 20.0)
            rush = rng.gamma(2.0, 15.0)
            pos = "WR" if i < 6 else "RB"
            rows.append({
                "player_id": pid,
                "player_display_name": nm,
                "position": pos,
                "season": 2023, "week": (g % 17) + 1,
                "receiving_yards": rec if i < 6 else 0.0,
                "rushing_yards": rush if i >= 6 else 0.0,
                "passing_yards": 0.0, "receptions": rec / 12,
                "passing_tds": 0, "rushing_tds": rush // 25, "receiving_tds": rec // 60,
            })
    return pd.DataFrame(rows)


def test_build_snapshot_prices_props():
    df = _small_stats()
    spec = []
    for idx in range(6):
        spec.append((f"WR{idx}", "receiving_yards", 60.0))
    snap = ss.build_snapshot(df, specs=spec, n=2000)
    assert snap["schema_version"] == "1.0"
    assert len(snap["props"]) > 0
    p = snap["props"][0]
    assert {"player", "p_over", "mean", "median", "ci_low", "ci_high",
            "edge", "kelly_stake"} <= set(p.keys())
    assert 0.0 <= p["p_over"] <= 1.0
    assert p["ci_low"] <= p["ci_high"]
    # honest framing present
    assert "honesty" in snap
    assert snap["honesty"]  # non-empty honest statement


def test_snapshot_skips_unresolved_player_silently():
    df = _small_stats()
    spec = [("NoSuchPlayer", "receiving_yards", 60.0),
            ("WR0", "receiving_yards", 60.0)]
    snap = ss.build_snapshot(df, specs=spec, n=2000)
    # unresolved player dropped, resolvable one kept
    names = [p["player"] for p in snap["props"]]
    assert "NoSuchPlayer" not in names
    assert "WR0" in names


def test_signed_envelope_verifies_over_exact_bytes():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from ios.backend import signing
    key = Ed25519PrivateKey.generate()                 # test-only, never stored
    snap = {"schema_version": "1.0", "props": [{"p_over": 0.4321, "player": "WR0/é"}]}
    env = ss.make_envelope(snap, key, unsigned=False)
    trusted = {signing.key_id(key): signing.public_raw(key)}
    assert signing.verify_envelope(env, trusted) == snap
    assert set(env) == {"alg", "key_id", "payload_b64", "sig_b64"}


def test_tampered_payload_or_signature_is_rejected():
    import base64

    import pytest
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from ios.backend import signing
    key = Ed25519PrivateKey.generate()
    env = ss.make_envelope({"props": [{"p_over": 0.4}]}, key, unsigned=False)
    trusted = {signing.key_id(key): signing.public_raw(key)}
    body = bytearray(base64.b64decode(env["payload_b64"]))
    body[-3] ^= 0x01                                   # flip one bit of the payload
    bad = dict(env, payload_b64=base64.b64encode(bytes(body)).decode())
    with pytest.raises(signing.SigningError, match="BAD_SIGNATURE"):
        signing.verify_envelope(bad, trusted)
    other = Ed25519PrivateKey.generate()               # right key_id, wrong key
    forged = dict(env, sig_b64=base64.b64encode(other.sign(base64.b64decode(env["payload_b64"]))).decode())
    with pytest.raises(signing.SigningError, match="BAD_SIGNATURE"):
        signing.verify_envelope(forged, trusted)


def test_unknown_key_id_and_unsigned_are_rejected():
    import pytest
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from ios.backend import signing
    key = Ed25519PrivateKey.generate()
    env = ss.make_envelope({"props": []}, key, unsigned=False)
    with pytest.raises(signing.SigningError, match="UNKNOWN_KEY_ID"):
        signing.verify_envelope(env, {"0000000000000000": signing.public_raw(key)})
    dev = ss.make_envelope({"props": []}, None, unsigned=True)
    assert dev["unsigned"] is True and dev["sig_b64"] is None
    with pytest.raises(signing.SigningError, match="UNSIGNED"):
        signing.verify_envelope(dev, {signing.key_id(key): signing.public_raw(key)})


def test_no_key_fails_closed_unless_unsigned_is_explicit():
    import pytest

    from ios.backend import signing
    with pytest.raises(signing.SigningError):
        ss.make_envelope({"props": []}, None, unsigned=False)


def test_key_loader_rejects_bad_material_without_echoing_it(monkeypatch):
    import pytest

    from ios.backend import signing
    monkeypatch.setenv("PROPDESK_TEST_KEY", "not-base64-secret-value")
    with pytest.raises(signing.SigningError) as exc:
        signing.load_private_key("PROPDESK_TEST_KEY")
    assert "not-base64-secret-value" not in str(exc.value)
    monkeypatch.delenv("PROPDESK_TEST_KEY")
    assert signing.load_private_key("PROPDESK_TEST_KEY") is None
