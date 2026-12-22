"""v1.9.154: a download connects only to the address the fetch safety check
approved. A host that answers a public address to the check and a LAN address
afterwards (DNS rebinding) no longer reaches the LAN, and the 120 s answer
cache can't be used to do that."""
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import urllib3.util.connection as u3conn

import _harness
from backend.middleware import validation as v

PUBLIC_IP = "93.184.216.34"
_real_gai = socket.getaddrinfo


def _answers(table):
    """getaddrinfo that answers for test host names from `table` (a list is
    used up one answer per lookup, the last one repeating) and passes every
    other name (and IP literals) to the real resolver."""
    calls = {}

    def gai(host, *args, **kwargs):
        if host in table:
            seq = table[host]
            n = calls.get(host, 0)
            calls[host] = n + 1
            ip = seq[min(n, len(seq) - 1)] if isinstance(seq, list) else seq
            fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
            return [(fam, socket.SOCK_STREAM, 6, "", (ip, args[0] if args else 0))]
        return _real_gai(host, *args, **kwargs)
    return gai


def _record_connections():
    """Put a recorder under the pin hook: every connection attempt is noted
    and refused, so nothing leaves the machine."""
    seen = []

    def recorder(address, *args, **kwargs):
        seen.append((str(address[0]), address[1]))
        raise ConnectionRefusedError("test: no real connection")
    v._pin_installed = False
    u3conn.create_connection = recorder
    v._install_pin_hook()
    return seen


def _no_proxy():
    return mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"})


def test_rebinding_after_check_still_connects_to_checked_address():
    v._RESOLVE_CACHE.clear()
    seen = _record_connections()
    # First lookup public, every later one the LAN.
    with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", _answers({"rebind.test": [PUBLIC_IP, "127.0.0.1"]})):
        try:
            v.safe_get("http://rebind.test:8081/a.jpg", strict=True, timeout=2)
        except Exception:
            pass
    assert seen == [(PUBLIC_IP, 8081)], seen


def test_cached_public_answer_is_where_the_connection_goes():
    # The check passes on a cached public answer while DNS now says LAN: the
    # connection goes to the public address the check approved, never the LAN.
    v._RESOLVE_CACHE.clear()
    seen = _record_connections()
    with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", _answers({"cached.test": PUBLIC_IP})):
        v._resolve_all("cached.test")
    with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", _answers({"cached.test": "127.0.0.1"})):
        try:
            v.safe_get("http://cached.test/a.jpg", strict=True, timeout=2)
        except Exception:
            pass
    assert seen == [(PUBLIC_IP, 80)], seen


def test_private_answer_is_still_refused():
    v._RESOLVE_CACHE.clear()
    seen = _record_connections()
    with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", _answers({"lan.test": "192.168.1.10"})):
        try:
            v.safe_get("http://lan.test/a.jpg", strict=True, timeout=2)
            raise AssertionError("should have been refused")
        except ValueError:
            pass
    assert seen == []


def test_unchecked_host_is_refused_inside_a_pin():
    _record_connections()
    v._PINS.map = {"hosts": {"checked.test": [v.ipaddress.ip_address(PUBLIC_IP)]}, "via": set()}
    try:
        u3conn.create_connection(("other.test", 80))
        raise AssertionError("should have been refused")
    except ConnectionRefusedError:
        raise AssertionError("reached the connection for an unchecked host")
    except OSError as e:
        assert "not the address that was checked" in str(e)
    finally:
        v._PINS.map = None


def test_unresolvable_host_is_refused_not_looked_up_later():
    v._RESOLVE_CACHE.clear()
    seen = _record_connections()
    with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", side_effect=socket.gaierror("stall")):
        try:
            v.safe_get("http://flaky.test/api/movie/1/poster", timeout=2)
            raise AssertionError("should have been refused")
        except ValueError as e:
            assert "could not be resolved" in str(e)
    assert seen == []


def test_real_download_reaches_approved_address_with_its_own_host_name():
    # End to end with a real socket: the name resolves (in the test) to this
    # machine, the safe internal path lets it through, and the server sees the
    # original Host header.
    v._RESOLVE_CACHE.clear()
    v._pin_installed = False
    u3conn.create_connection = _ORIGINAL_CREATE
    hosts = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hosts.append(self.headers.get("Host"))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with _no_proxy(), mock.patch.object(v.socket, "getaddrinfo", _answers({"own.test": "127.0.0.1"})):
            r = v.safe_get(f"http://own.test:{port}/api/movie/1/poster", timeout=5)
        assert r.status_code == 200 and r.content == b"ok"
        assert hosts == [f"own.test:{port}"], hosts
    finally:
        srv.shutdown()


_ORIGINAL_CREATE = u3conn.create_connection
if getattr(_ORIGINAL_CREATE, "_simposter_pin", False):
    raise RuntimeError("pin hook already installed before the test started")


def _restore():
    u3conn.create_connection = _ORIGINAL_CREATE
    v._pin_installed = False
    v._PINS.map = None


if __name__ == "__main__":
    tests = [v_ for k, v_ in list(globals().items()) if k.startswith("test_")]

    def wrap(f):
        def run():
            try:
                f()
            finally:
                _restore()
        run.__name__ = f.__name__
        return run
    _harness.run([wrap(t) for t in tests])
