"""HTTP endpoint that serves the signed prop snapshot (the app's live backend).

Wraps the same snapshot builder as snapshot_server.py behind a real HTTP GET,
so the iOS app (or any client) can fetch the signed JSON live instead of only
reading a bundled asset. The iPhone still holds NO odds key and does no heavy
compute - the server prices, signs, and serves.

Honest framing enforced here too: the snapshot carries the distribution + CI
and the explicit no-guaranteed-edge statement; this endpoint never reports a
money edge.

Uses http.server (stdlib) - no framework dependency, deployable anywhere.
Run:  venv/bin/python ios/backend/props_api.py --stats cache/player_stats.csv \
          --port 8080            # needs PROPDESK_SIGNING_KEY; --unsigned for local dev
Fetch: GET /snapshot   -> signed JSON
        GET /health    -> {"ok": true}
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import pandas as pd

from nflprops import load_stats

# sibling import that works both when run as a script (ios/backend/) and when
# imported from the test suite
try:
    from . import signing
    from .snapshot_server import build_snapshot, make_envelope
except ImportError:  # pragma: no cover - run directly as a script
    import signing  # type: ignore[no-redef]
    from snapshot_server import build_snapshot, make_envelope


class _ConfigServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying the app's runtime config (typed)."""
    stats: pd.DataFrame
    n: int = 15000
    ci: float = 0.95
    signing_key: object | None = None   # Ed25519PrivateKey; never logged
    unsigned: bool = False              # explicit local-dev mode only
    specs: list | None = None   # optional (player, stat, line) override


class SnapshotHandler(BaseHTTPRequestHandler):
    server_version = "PropDeskBackend/0.1"

    def log_message(self, format: str, *args):  # suppress default stderr spam
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, json.dumps({"ok": True}).encode())
            return
        if path != "/snapshot":
            self._send(404, json.dumps({"error": "not found"}).encode())
            return
        try:
            specs = getattr(self.server, "specs", None)
            if specs:
                snap = build_snapshot(self.server.stats, specs=specs,
                                      n=self.server.n, ci=self.server.ci)
            else:
                snap = build_snapshot(self.server.stats,
                                      n=self.server.n, ci=self.server.ci)
            env = make_envelope(snap, self.server.signing_key, self.server.unsigned)
            self._send(200, json.dumps(env).encode())
        except Exception as exc:  # noqa: BLE001 - must never leak internals to HTTP client
            self._send(500, json.dumps({"error": "internal"}).encode())
            print(f"[props_api] snapshot error: {exc!r}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", required=True)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--signing-key-env", default=signing.DEFAULT_KEY_ENV)
    ap.add_argument("--unsigned", action="store_true", help="local development only")
    ap.add_argument("--ci", type=float, default=0.95)
    ap.add_argument("--n", type=int, default=15000)
    args = ap.parse_args()

    try:
        key = signing.load_private_key(args.signing_key_env)
    except signing.SigningError as exc:
        raise SystemExit(f"error: {exc}") from None
    if key is None and not args.unsigned:
        raise SystemExit(f"error: no signing key in {args.signing_key_env}; refusing to serve "
                         "unsigned snapshots (pass --unsigned for local development)")
    print(f"loading stats from {args.stats} ...")
    df = load_stats(args.stats)

    server = _ConfigServer((args.host, args.port), SnapshotHandler)
    server.stats = df          # cheap: snapshot priced on demand (batch precompute
    server.n = args.n          # would be a background job re-uploading a signed file)
    server.ci = args.ci
    server.signing_key = key
    server.unsigned = args.unsigned
    print(f"PropDesk backend on http://{args.host}:{args.port}")
    print(f"  GET /snapshot  ({'signed' if key is not None else 'UNSIGNED - local dev only'})")
    print("  GET /health")
    print(f"  pricing n={args.n}, ci={args.ci}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
        server.server_close()


if __name__ == "__main__":
    main()