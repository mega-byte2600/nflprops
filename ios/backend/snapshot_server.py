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
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

from nflprops import Engine, projection  # noqa: F401  (v2 path, S5)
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


SCHEMA_VERSION = "2.0"
DEFAULT_SPECS = [            # (player, stat): lines are derived, never hard-coded (ADR-0004)
    ("Justin Jefferson", "receiving_yards"),
    ("Tyreek Hill", "receiving_yards"),
    ("Derrick Henry", "rushing_yards"),
    ("Patrick Mahomes", "passing_yards"),
    ("A.J. Brown", "receiving_yards"),
]
TD_STATS = {"rushing_tds", "receiving_tds", "passing_tds"}
LINE_WINDOW = 8
ILLUSTRATIVE = f"illustrative:median_last_{LINE_WINDOW}_games_plus_half"
ENGINE_LABEL_NOTE = ("engine v1: the ADR-0003 gate results apply to projection v2, so every "
                     "prop here is experimental until the snapshot moves to v2 (S5)")


def illustrative_line(stats_df, pid: str, stat: str) -> float | None:
    """Book-style half-point line from the player's own recent games (ADR-0004).

    TDs use 0.5. Yardage uses floor(median of the last 8 games) + 0.5. Never a market line.
    """
    if stat in TD_STATS:
        return 0.5
    g = stats_df[(stats_df["player_id"] == pid) & stats_df[stat].notna()]
    g = g.sort_values(["season", "week"]).tail(LINE_WINDOW)
    if len(g) < LINE_WINDOW:
        return None
    return float(math.floor(float(g[stat].median()))) + 0.5


def data_as_of(stats_df) -> dict:
    last = stats_df.sort_values(["season", "week"]).iloc[-1]
    return {"season": int(last["season"]), "week": int(last["week"])}


def build_snapshot(stats_df, specs=DEFAULT_SPECS, n: int = 20000, seed: int = 42,
                   now: datetime | None = None, audit: dict | None = None) -> dict:
    """Price (player, stat[, line]) props into a schema-2.0 snapshot.

    A third element in a spec is a caller-provided line (tests, local tools), labelled
    `line_source: "provided"`; otherwise the line is illustrative (ADR-0004). `edge` stays null
    until a real, timestamped market price exists. Each prop carries 20 quantiles for the
    ADR-0008 dotplot and its 10th-90th percentile range.
    """
    now = now or datetime.now(timezone.utc)
    eng = Engine(stats_df, seed=seed)
    props = []
    for spec in specs:
        pname, stat = spec[0], spec[1]
        try:
            pid = d.resolve_player(stats_df, pname, stat)
        except KeyError:
            continue  # no usage data for this name/stat; skip honestly
        if len(spec) > 2:
            line, source = float(spec[2]), "provided"
        else:
            line, source = illustrative_line(stats_df, pid, stat), ILLUSTRATIVE
            if line is None:
                continue  # too little recent history for an honest line
        fc = eng.forecast(pid, stat, line, n=n, ci_level=0.80)
        if fc is None:
            continue
        x = np.asarray(fc.samples, dtype=float)
        q20 = np.percentile(x, (np.arange(20) + 0.5) * 5.0)   # dotplot: each dot = 1 in 20
        props.append({
            "player": pname, "stat": stat, "line": line,
            "line_source": source, "line_as_of": now.date().isoformat(),
            "p_over": round(float(fc.p_over), 4),
            "mean": round(float(fc.mean), 1), "median": round(float(fc.median), 1),
            "q10": round(float(fc.ci[0]), 1), "q90": round(float(fc.ci[1]), 1),
            "quantiles20": [round(float(v), 1) for v in q20],
            "edge": None,            # no market price: never an edge (ADR-0004)
            "label": "experimental", "label_reason": ENGINE_LABEL_NOTE,
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_utc": now.isoformat(timespec="seconds"),
        "data_as_of": data_as_of(stats_df),
        "audit_as_of": (audit or {}).get("as_of"),
        "engine": {"name": "nflprops-v1-engine", "n_monte_carlo": n, "interval": 0.80,
                   "seed": seed},
        "attribution": "Data: nflverse (CC-BY-4.0)",
        "honesty": ("distributions, not picks; no market prices yet, so no edge; judged by "
                    "calibration over many props, not short-run results"),
        "props": props,
    }


LABEL_REASON = {
    "decision-grade": "passes the calibration gate and beats the stacked baseline (ADR-0003)",
    "modest edge": "passes the calibration gate; small edge over the naive baseline only",
    "experimental": ("does not pass the calibration gate yet (ADR-0003), so no probability "
                     "is shown; the range is for context"),
}


def next_slate(games):
    """The earliest week of the latest season in which no game has been played yet."""
    g = games[games["season"] == games["season"].max()]
    weeks = sorted(w for w, gw in g.groupby("week") if gw["home_score"].isna().all())
    if not weeks:
        return g.iloc[0:0]
    return g[(g["week"] == weeks[0]) & g["total_line"].notna() & g["spread_line"].notna()]


def build_snapshot_v2(weeks, games, audit: dict, now: datetime | None = None,
                      top_n: int = 12, depth_charts=None, lines_fetched: str | None = None
                      ) -> dict:
    """Schema 2.1 snapshot priced by projection v2 for the next unplayed week (S5).

    Every stat uses the parameters and recalibration the independent review approved
    (docs/audit/latest.json) and carries that audit's label. Lines are illustrative
    (prior 8 games: floor(median) + 0.5; TDs 0.5). Per stat, the `top_n` players with the
    highest projected volume on teams playing that week are priced.
    """
    from nflprops import projection as P
    from nflprops import sources as S
    now = now or datetime.now(timezone.utc)
    cfgs = P.params_from_audit(audit)
    implied = S.implied_team_totals(games)
    slate = next_slate(games)
    season = int(games["season"].max())
    # Only use current-season weeks that are complete for every played game (finding 2).
    done = P.complete_week(weeks, games, season)
    if done is not None:
        weeks = weeks[(weeks.season < season) | (weeks.week <= done)]
    roster = P.current_rosters(depth_charts) if depth_charts is not None else None
    names = (weeks.dropna(subset=["player_display_name"])
             .drop_duplicates("player_id", keep="last")
             .set_index("player_id")["player_display_name"])
    props = []
    for stat, cfg in cfgs.items():
        loc = P.price_next_games(weeks, implied, slate, stat, cfg, roster=roster)
        passes = cfg.get("gate") == "PASS"
        if loc.empty:
            continue
        vol = loc["lam"] if stat in P.TDS else loc["mu"] * loc["pi"]
        loc = loc.assign(_vol=vol).sort_values("_vol", ascending=False).head(top_n)
        for _, r in loc.iterrows():
            q = P.ppf(r, stat, cfg["disp"], cfg["nu"], [0.10, 0.50, 0.90])
            props.append({
                "player": str(names.get(r["player_id"], r["player_id"])),
                "team": r["team"], "opponent": r["opponent"], "gameday": str(r["gameday"]),
                "stat": stat, "line": float(r["line"]),
                "line_source": ILLUSTRATIVE, "line_as_of": now.date().isoformat(),
                # ADR-0003: a stat that fails the gate is not shown with a probability.
                "p_over": round(float(r["p_over"]), 4) if passes else None,
                "mean": round(float(r["_vol"]), 1), "median": round(q[1], 1),
                "q10": round(q[0], 1), "q90": round(q[2], 1),
                "quantiles20": [round(v, 1) for v in P.quantiles20(r, stat, cfg["disp"],
                                                                     cfg["nu"])],
                "edge": None,
                "label": cfg["label"], "label_reason": LABEL_REASON.get(cfg["label"]),
            })
    reg = weeks[weeks.get("season_type", "REG") == "REG"]
    slate_week = int(slate["week"].min()) if len(slate) else None
    gap_note = None
    if done is not None and slate_week is not None and slate_week - done > 1:
        gap_note = (f"Prices use games through week {done}; week {done + 1} is not included "
                    f"yet, so these are {slate_week - done} games ahead (the calibration audit "
                    "scored one game ahead).")
    return {
        "schema_version": "2.1",
        "generated_utc": now.isoformat(timespec="seconds"),
        "data_as_of": ({"season": season, "week": done} if done is not None
                       else data_as_of(reg)),
        "audit_as_of": audit.get("as_of"),
        "data_gap_note": gap_note,
        "engine": {"name": "nflprops-projection-v2", "n_monte_carlo": 0, "interval": 0.80,
                   "seed": 0,
                   "interval_note": ("q10-q90 is nominally 80%; for TD counts it covers more "
                                     "(about 96%) because the outcomes are whole numbers")},
        "attribution": ("Data: nflverse (CC-BY-4.0). Game totals: current pre-game lines "
                        "from nflverse schedules (not closing lines)"
                        + (f", fetched {lines_fetched}" if lines_fetched else "")),
        "honesty": ("distributions, not picks, and each assumes the player plays (injury "
                    "status is not used yet); lines are illustrative and there are no market "
                    "prices, so no edge; judged by calibration over many props"),
        "props": sorted(props, key=lambda p: (p["gameday"], p["team"], p["player"], p["stat"])),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--signing-key-env", default=signing.DEFAULT_KEY_ENV,
                    help="environment variable holding the base64 Ed25519 seed")
    ap.add_argument("--unsigned", action="store_true",
                    help="local development only: write an UNSIGNED snapshot")
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--current", nargs="*", default=[],
                    help="current-season weekly stats (stats_player_week_<season>.csv)")
    ap.add_argument("--games", help="nflverse schedules (games.csv); enables projection v2")
    ap.add_argument("--depth-charts",
                    help="nflverse depth_charts_<season>.csv: current team, unlisted not priced")
    ap.add_argument("--audit", default="docs/audit/latest.json",
                    help="audit JSON whose as-of date is recorded in the snapshot")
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
    audit = None
    try:
        with open(args.audit) as f:
            audit = json.load(f)
    except (OSError, ValueError):
        pass
    if args.games:
        import pandas as pd

        from nflprops import sources as S
        weeks = S.player_weeks(df, [pd.read_csv(c, low_memory=False) for c in args.current])
        if not audit:
            print("error: projection v2 needs the audit parameters (--audit)", file=sys.stderr)
            sys.exit(2)
        dc = (pd.read_csv(args.depth_charts, low_memory=False)
              if args.depth_charts else None)
        fetched = datetime.fromtimestamp(os.path.getmtime(args.games), timezone.utc)
        snap = build_snapshot_v2(weeks, pd.read_csv(args.games), audit, depth_charts=dc,
                                 lines_fetched=fetched.strftime("%b %-d, %Y, %H:%M UTC"))
    else:
        snap = build_snapshot(df, n=args.n, audit=audit)
    out = make_envelope(snap, key, args.unsigned)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    state = f"signed, key_id {out['key_id']}" if key is not None else "UNSIGNED (dev only)"
    print(f"wrote {args.out}: {len(snap['props'])} props ({state})")


if __name__ == "__main__":
    main()