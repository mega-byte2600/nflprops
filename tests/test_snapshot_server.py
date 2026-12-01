"""Tests for the iOS backend snapshot server (honest keyless prop pricing)."""

import json
import math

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
    spec = [(f"WR{idx}", "receiving_yards", 60.0) for idx in range(6)]
    snap = ss.build_snapshot(df, specs=spec, n=2000)
    assert snap["schema_version"] == "2.0"
    assert len(snap["props"]) > 0
    p = snap["props"][0]
    assert {"player", "stat", "line", "line_source", "line_as_of", "p_over", "mean", "median",
            "q10", "q90", "quantiles20", "edge", "label"} <= set(p)
    assert 0.0 <= p["p_over"] <= 1.0
    assert p["q10"] <= p["median"] <= p["q90"]
    assert len(p["quantiles20"]) == 20 and p["quantiles20"] == sorted(p["quantiles20"])
    assert snap["honesty"] and snap["attribution"].startswith("Data: nflverse")
    assert snap["data_as_of"] == {"season": 2023, "week": 17}


def test_lines_are_illustrative_and_never_carry_an_edge():
    df = _small_stats()
    snap = ss.build_snapshot(df, specs=[("WR0", "receiving_yards"), ("RB6", "rushing_tds")],
                             n=2000)
    by = {(p["player"], p["stat"]): p for p in snap["props"]}
    yards = by[("WR0", "receiving_yards")]
    assert yards["line_source"].startswith("illustrative:")
    assert yards["line"] % 1 == 0.5                       # book-style half point
    assert by[("RB6", "rushing_tds")]["line"] == 0.5
    for p in snap["props"]:
        assert p["edge"] is None                          # ADR-0004: no market, no edge
        assert p["label"] == "experimental"               # v1 engine until S5


def test_golden_snapshot_is_stable():
    """The Python<->Swift contract fixture (snapshot-contract). Regenerate deliberately with
    `python -m tests.test_snapshot_server` and review the diff if the schema changes."""
    import pathlib
    golden = pathlib.Path(__file__).parent / "fixtures" / "snapshot_golden.json"
    got = _golden_payload()
    _assert_contract_equal(json.loads(golden.read_text()), got)
    for p in got["props"]:                            # numbers: coherent, not version-exact
        assert 0.0 <= p["p_over"] <= 1.0
        assert p["q10"] <= p["median"] <= p["q90"]
        assert p["quantiles20"] == sorted(p["quantiles20"])


def _assert_contract_equal(want, got, path="$"):
    """The contract is the SHAPE: keys, strings, types and lengths match exactly. Simulated
    numbers depend on NumPy/SciPy versions, so they are checked for type and coherence (see
    test_build_snapshot_prices_props), not for equality (CI drift: q10 12.4 vs 12.0)."""
    if isinstance(want, dict):
        assert isinstance(got, dict) and set(want) == set(got), path
        for k in want:
            _assert_contract_equal(want[k], got[k], f"{path}.{k}")
    elif isinstance(want, list):
        assert isinstance(got, list) and len(want) == len(got), path
        for i, (w, g) in enumerate(zip(want, got)):
            _assert_contract_equal(w, g, f"{path}[{i}]")
    elif isinstance(want, bool) or want is None or isinstance(want, str):
        assert want == got, path
    else:
        assert isinstance(got, (int, float)) and not isinstance(got, bool), path
        assert not math.isnan(got), path


def _golden_payload():
    from datetime import datetime, timezone
    df = _small_stats()
    return ss.build_snapshot(df, specs=[("WR0", "receiving_yards"), ("RB6", "rushing_yards"),
                                        ("RB6", "rushing_tds")],
                             n=4000, seed=7, now=datetime(2026, 12, 1, tzinfo=timezone.utc),
                             audit={"as_of": "2026-11-27"})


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


def _test_vector_key():
    """PUBLIC test-vector key: seed = SHA-256 of a fixed published string. Test-only; the app
    never trusts it in Release builds. Anyone can rebuild it, which is the point."""
    import hashlib

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(
        hashlib.sha256(b"propdesk-public-test-vector-v1").digest())


def test_signed_golden_fixture_verifies_with_the_test_vector_key():
    import pathlib

    from ios.backend import signing
    env = json.loads((pathlib.Path(__file__).parent / "fixtures" /
                      "snapshot_golden_signed.json").read_text())
    key = _test_vector_key()
    payload = signing.verify_envelope(env, {signing.key_id(key): signing.public_raw(key)})
    assert payload["schema_version"] == "2.0" and len(payload["props"]) == 3


if __name__ == "__main__":   # regenerate the golden fixture deliberately
    import pathlib
    out = pathlib.Path(__file__).parent / "fixtures" / "snapshot_golden.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(_golden_payload(), indent=1, sort_keys=True, ensure_ascii=False)
                   + "\n")
    print("wrote", out)
    signed = out.parent / "snapshot_golden_signed.json"   # what the Swift tests verify
    signed.write_text(json.dumps(ss.make_envelope(_golden_payload(), _test_vector_key(), False),
                                 indent=1) + "\n")
    print("wrote", signed)


def test_v2_snapshot_applies_audit_labels_and_never_an_edge():
    """S5: labels and parameters come from the audit file; slate = next unplayed week."""
    import numpy as np
    rows = []
    for pid, team in (("a", "KC"), ("b", "LV")):
        for season in (2025, 2026):
            for w in range(1, 13):
                rows.append({"player_id": pid, "player_display_name": pid.upper(),
                             "position": "WR", "season": season, "week": w,
                             "season_type": "REG", "recent_team": team,
                             "receiving_yards": 40.0 + 5 * (w % 4)})
    weeks = pd.DataFrame(rows)
    games = pd.DataFrame({
        "season": [2026, 2026], "week": [12, 13], "home_team": ["KC", "KC"],
        "away_team": ["LV", "LV"], "spread_line": [3.0, 2.5], "total_line": [44.0, 45.5],
        "gameday": ["2026-11-29", "2026-12-06"], "home_score": [21.0, np.nan]})
    audit = {"as_of": "2026-11-27", "stats": [{
        "stat": "receiving_yards", "label": "modest edge", "gate": "PASS",
        "params": {"h": 8, "k": 2, "beta": 0.5, "nu": None, "disp": 2.0,
                   "platt_a": 0.0, "platt_b": 1.0}}]}
    snap = ss.build_snapshot_v2(weeks, games, audit)
    assert snap["schema_version"] == "2.1" and snap["audit_as_of"] == "2026-11-27"
    assert {p["player"] for p in snap["props"]} == {"A", "B"}
    for p in snap["props"]:
        assert p["gameday"] == "2026-12-06"            # the next unplayed week only
        assert p["label"] == "modest edge" and p["edge"] is None
        assert p["line_source"].startswith("illustrative:")
        assert p["q10"] <= p["median"] <= p["q90"] and len(p["quantiles20"]) == 20


def test_v2_failing_stat_has_null_p_over_and_partial_week_is_not_claimed():
    """S5 acceptance (MVP_PLAN): a stat that fails the gate has p_over null. A week whose
    played games lack stats rows is not claimed in data_as_of (review finding 2)."""
    import numpy as np
    rows = []
    for pid, team in (("a", "KC"), ("b", "LV")):
        for season in (2025, 2026):
            for w in range(1, 13 if season == 2026 and pid == "a" else 12):  # wk12 partial
                rows.append({"player_id": pid, "player_display_name": pid.upper(),
                             "position": "WR", "season": season, "week": w,
                             "season_type": "REG", "recent_team": team,
                             "receiving_yards": 40.0 + 5 * (w % 4)})
    weeks = pd.DataFrame(rows)
    games = pd.DataFrame({
        "season": [2026] * 3, "week": [11, 12, 13], "home_team": ["KC"] * 3,
        "away_team": ["LV"] * 3, "spread_line": [3.0, 2.0, 2.5],
        "total_line": [44.0, 43.0, 45.5], "gameday": ["2026-11-22", "2026-11-29", "2026-12-06"],
        "home_score": [20.0, 17.0, np.nan]})
    audit = {"as_of": "2026-11-27", "stats": [{
        "stat": "receiving_yards", "label": "experimental", "gate": "FAIL",
        "params": {"h": 8, "k": 2, "beta": 0.5, "nu": None, "disp": 2.0,
                   "platt_a": 0.0, "platt_b": 1.0}}]}
    snap = ss.build_snapshot_v2(weeks, games, audit)
    assert snap["data_as_of"] == {"season": 2026, "week": 11}
    assert snap["props"] and all(p["p_over"] is None for p in snap["props"])
    assert "assumes the player plays" in snap["honesty"]
    assert "week 12 is not included" in snap["data_gap_note"]


def test_v2_prices_traded_player_on_current_team_and_skips_unlisted():
    import numpy as np
    rows = []
    for pid, team in (("traded", "CLE"), ("cut", "NO")):
        for season in (2025, 2026):
            for w in range(1, 12):
                rows.append({"player_id": pid, "player_display_name": pid,
                             "position": "WR", "season": season, "week": w,
                             "season_type": "REG", "recent_team": team,
                             "receiving_yards": 45.0 + 3 * (w % 5)})
    weeks = pd.DataFrame(rows)
    games = pd.DataFrame({"season": [2026, 2026], "week": [11, 13], "home_team": ["NO", "NO"],
                          "away_team": ["CLE", "TB"], "spread_line": [1.0, -2.5],
                          "total_line": [41.0, 44.5], "gameday": ["2026-11-22", "2026-12-06"],
                          "home_score": [20.0, np.nan]})
    games = pd.concat([games, pd.DataFrame({"season": [2026], "week": [11],
                       "home_team": ["CLE"], "away_team": ["NO"], "spread_line": [0.0],
                       "total_line": [40.0], "gameday": ["2026-11-22"],
                       "home_score": [10.0]})]).iloc[[0, 1]]
    depth = pd.DataFrame({"dt": ["2026-11-30T07:00:00Z"], "team": ["NO"],
                          "gsis_id": ["traded"]})
    audit = {"as_of": "2026-11-27", "stats": [{
        "stat": "receiving_yards", "label": "modest edge", "gate": "PASS",
        "params": {"h": 8, "k": 2, "beta": 0.5, "nu": None, "disp": 2.0,
                   "platt_a": 0.0, "platt_b": 1.0}}]}
    snap = ss.build_snapshot_v2(weeks, games, audit, depth_charts=depth)
    assert [(p["player"], p["team"], p["opponent"]) for p in snap["props"]] == \
        [("traded", "NO", "TB")]
