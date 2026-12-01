"""Snapshot server for the NFL prop decision app.

The iPhone app does NOT hold an odds key or do heavy compute. This script runs
the honest engine (per-player marginals + Gaussian copula + Monte Carlo with
95% CI) server-side, and writes a SIGNED, static JSON snapshot the iOS app
reads. That is the dkori-protect architecture: batch precompute once, serve a
signed snapshot, no API key in the client (standing secrets rule).

Keyless-first: it prices from nflverse box statistics (cache/player_stats.csv)
already on disk. Live multi-book odds hydration is a documented next step
(gated on the user's provider key) - until then, odds fields are None and the
engine honestly reports it cannot compute a de-vigged fair price.

VERIFIED = runs on real data and produces a well-formed, schema-checked,
self-authenticating snapshot (see docs/ELITE_ROADMAP or tests). Does NOT claim
a money edge - it reports distribution + CI and defers to the sharp anchor.

Usage:
  venv/bin/python ios/backend/snapshot_server.py --stats cache/player_stats.csv \
      --out ios/backend/props_snapshot.json            # needs PROPDESK_SIGNING_KEY
  venv/bin/python ios/backend/snapshot_server.py ... --unsigned   # local dev only

Signing (ADR-0002): Ed25519 over the exact payload bytes (see signing.py). The server
holds the private key (env PROPDESK_SIGNING_KEY); the app embeds only the public key. With
no key the server FAILS CLOSED unless --unsigned is passed explicitly for local development.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from nflprops import Engine
from nflprops import data as d

try:
    from . import signing
except ImportError:  # pragma: no cover - run directly as a script
    import signing  # type: ignore[no-redef]


def make_envelope(snap: dict, key, unsigned: bool) -> dict:
    """Sign the snapshot, or fail closed. Unsigned only when explicitly requested."""
    if key is not None:
        return signing.sign_envelope(snap, key)
    if unsigned:
        return signing.unsigned_envelope(snap)
    raise signing.SigningError(
        f"no signing key: set {signing.DEFAULT_KEY_ENV} (or pass --unsigned for local dev)")


DEFAULT_SPECS = [
    ("Justin Jefferson", "receiving_yards", 70.5),
    ("Tyreek Hill", "receiving_yards", 70.5),
    ("Derrick Henry", "rushing_yards", 55.5),
    ("Patrick Mahomes", "passing_yards", 275.5),
    ("A.J. Brown", "receiving_yards", 65.5),
]


def build_snapshot(stats_df, specs=DEFAULT_SPECS, n: int = 20000,
                   ci: float = 0.95) -> dict:
    """Price a set of canonical (player, stat, line) props; return the snapshot."""
    eng = Engine(stats_df)
    props = []
    for pname, stat, line in specs:
        try:
            pid = d.resolve_player(stats_df, pname, stat)
        except KeyError:
            continue  # no usage data for this name/stat; skip honestly
        fc = eng.forecast(pid, stat, line, n=n, ci_level=ci)
        if fc is None:
            continue
        lo, hi = fc.ci
        props.append({
            "player": pname, "stat": stat, "line": line,
            "p_over": round(float(fc.p_over), 4),
            "mean": round(float(fc.mean), 1),
            "median": round(float(fc.median), 1),
            "ci_low": round(float(lo), 1),
            "ci_high": round(float(hi), 1),
            "ci_level": ci,
            # honest: no de-vigged fair price until an odds provider is wired
            "fair_price_honest_note": ("no live odds wired yet (keyless); "
                                       "p_over is model distribution, not "
                                       "a market fair price"),
            "edge": None, "kelly_stake": None,
        })
    return {
        "schema_version": "1.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "engine": {"ci_default": ci, "n_monte_carlo": n},
        "honesty": ("distributions + CI only; no guaranteed winners; "
                    "judged by CLV/calibration over many bets, not short-run ROI"),
        "props": props,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--signing-key-env", default=signing.DEFAULT_KEY_ENV,
                    help="environment variable holding the base64 Ed25519 seed")
    ap.add_argument("--unsigned", action="store_true",
                    help="local development only: write an UNSIGNED snapshot")
    ap.add_argument("--ci", type=float, default=0.95)
    ap.add_argument("--n", type=int, default=20000)
    args = ap.parse_args()

    from nflprops import load_stats
    try:
        key = signing.load_private_key(args.signing_key_env)
        if key is None and not args.unsigned:
            raise signing.SigningError(
                f"no signing key in {args.signing_key_env}; refusing to write an unsigned "
                "snapshot (pass --unsigned for local development)")
    except signing.SigningError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
    df = load_stats(args.stats)
    snap = build_snapshot(df, n=args.n, ci=args.ci)
    out = make_envelope(snap, key, args.unsigned)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    state = f"signed, key_id {out['key_id']}" if key is not None else "UNSIGNED (dev only)"
    print(f"wrote {args.out}: {len(snap['props'])} props ({state})")


if __name__ == "__main__":
    main()