"""v1.9.153: the fetch safety check looks a host up once per two minutes, not
four times per download."""
import socket
from unittest import mock

import _harness
from backend.middleware import validation as v

PUBLIC = [(socket.AF_INET, 0, 0, "", ("93.184.216.34", 0))]


def test_one_lookup_for_repeated_checks():
    v._RESOLVE_CACHE.clear()
    with mock.patch.object(v.socket, "getaddrinfo", return_value=PUBLIC) as gai:
        for _ in range(5):
            v.assert_fetch_url_safe("https://image.example/t/p/original/a.jpg")
    assert gai.call_count == 1


def test_expired_answer_is_looked_up_again():
    v._RESOLVE_CACHE.clear()
    with mock.patch.object(v.socket, "getaddrinfo", return_value=PUBLIC) as gai:
        v.assert_fetch_url_safe("https://image.example/a.jpg")
        v._RESOLVE_CACHE["image.example"] = (v._RESOLVE_CACHE["image.example"][0] - v._RESOLVE_TTL - 1,
                                             v._RESOLVE_CACHE["image.example"][1])
        v.assert_fetch_url_safe("https://image.example/a.jpg")
    assert gai.call_count == 2


def test_failed_lookup_is_not_kept():
    v._RESOLVE_CACHE.clear()
    with mock.patch.object(v.socket, "getaddrinfo", side_effect=socket.gaierror("stall")):
        assert v._resolve_all("flaky.example") == []
    with mock.patch.object(v.socket, "getaddrinfo", return_value=PUBLIC):
        assert v._resolve_all("flaky.example")


if __name__ == "__main__":
    _harness.run([v_ for k, v_ in list(globals().items()) if k.startswith("test_")])
