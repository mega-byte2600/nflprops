"""Tests for the HTTP backend (props_api.py)."""
import json
import threading

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ios.backend import props_api as api
from ios.backend import signing

TEST_KEY = Ed25519PrivateKey.generate()   # test-only key, generated per run, never stored


def _server():
    import test_snapshot_server as tss
    df = tss._small_stats()
    srv = api._ConfigServer(("127.0.0.1", 0), api.SnapshotHandler)
    srv.stats = df
    srv.n = 1000
    srv.ci = 0.95
    srv.signing_key = TEST_KEY
    return srv


def _start():
    srv = _server()
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, srv.server_address[1]


def test_health_endpoint():
    srv, port = _start()
    try:
        import urllib.request
        body = urllib.request.urlopen(f"http://127.0.0.1:{port}/health").read()
        assert json.loads(body) == {"ok": True}
    finally:
        srv.shutdown(); srv.server_close()


def test_snapshot_signed_and_validates():
    srv, port = _start()
    try:
        import urllib.request
        # use specs that resolve in the synthetic frame (WR0-WR5)
        srv.specs = [(f"WR{i}", "receiving_yards", 60.0) for i in range(6)]
        env = json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/snapshot").read())
        # verify Ed25519 over the exact payload bytes, as the iOS client does (ADR-0002)
        trusted = {signing.key_id(TEST_KEY): signing.public_raw(TEST_KEY)}
        payload = signing.verify_envelope(env, trusted)
        assert len(payload["props"]) > 0
        assert payload["honesty"]
    finally:
        srv.shutdown(); srv.server_close()


def test_unknown_path_404():
    srv, port = _start()
    try:
        import urllib.error
        import urllib.request
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/nope")
            assert False, "should 404"
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv.shutdown(); srv.server_close()

def test_server_without_key_fails_closed_with_500_and_no_payload():
    srv, port = _start()
    srv.signing_key = None
    srv.unsigned = False
    try:
        import urllib.error
        import urllib.request
        srv.specs = [("WR0", "receiving_yards", 60.0)]
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/snapshot")
            raise AssertionError("an unsigned snapshot must not be served")
        except urllib.error.HTTPError as e:
            assert e.code == 500
            assert json.loads(e.read()) == {"error": "internal"}
    finally:
        srv.shutdown(); srv.server_close()
