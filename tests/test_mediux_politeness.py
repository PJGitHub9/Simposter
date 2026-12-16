"""v1.9.40: MediUX's requests to API clients (fetch once and reuse, ETags,
wait the Retry-After of a 429, don't all sync on the hour)."""
import _harness
import threading
import time
from backend import mediux_client as mc


class Resp:
    def __init__(self, code, text='{"data": {"id": 1}}', headers=None):
        self.status_code, self.text, self.headers = code, text, headers or {}


class FakeSession:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, headers=None, timeout=None, allow_redirects=None):
        self.calls.append((url, dict(headers or {})))
        time.sleep(0.05)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return a(headers) if callable(a) else a


def reset(answers):
    mc._memo.clear(); mc._memo_locks.clear(); mc._hold_until = 0.0
    with mc.db.get_db() as c:
        mc._etag_table(c); c.execute("DELETE FROM mediux_etags"); c.commit()
    mc._session = FakeSession(answers)
    return mc._session


def test_same_request_is_reused():
    s = reset([Resp(200)])
    assert mc._json("/movies/1") == {"id": 1}
    assert mc._json("/movies/1") == {"id": 1}
    assert len(s.calls) == 1
    ths = [threading.Thread(target=mc._json, args=("/movies/2",)) for _ in range(20)]
    [t.start() for t in ths]; [t.join() for t in ths]
    assert len(s.calls) == 2, s.calls                       # 20 at once -> one request
    mc._json("/movies/1", fresh=True)
    assert len(s.calls) == 3                                # the Test button asks for real


def test_user_agent_names_simposter():
    s = reset([Resp(200)])
    mc._json("/movies/9")
    assert s.calls[0][1]["User-Agent"].startswith("Simposter/")


def test_etag_round_trip():
    s = reset([Resp(200, '{"data": {"v": 1}}', {"ETag": '"abc"'}),
               lambda h: Resp(304) if h.get("If-None-Match") == '"abc"' else Resp(200, '{"data": {"v": 2}}')])
    assert mc._json("/sets/5") == {"v": 1}
    mc._memo.clear()                                        # next sync
    assert mc._json("/sets/5") == {"v": 1}
    assert s.calls[1][1].get("If-None-Match") == '"abc"'


def test_long_429_holds_every_request():
    s = reset([Resp(429, "", {"Retry-After": "120"}), Resp(200)])
    try:
        mc._json("/movies/3"); assert False
    except mc._RateLimited:
        pass
    assert 100 < mc.held_seconds() <= 120
    try:
        mc._json("/movies/4"); assert False
    except mc._RateLimited:
        pass
    assert len(s.calls) == 1                                 # nothing sent while held
    mc._hold_until = 0.0


def test_short_429_waits_then_carries_on():
    s = reset([Resp(429, "", {"Retry-After": "1"}), Resp(200)])
    t = time.time()
    assert mc._json("/movies/6") == {"id": 1}
    assert time.time() - t >= 0.9 and len(s.calls) == 2


def test_rate_limit_does_not_pause_mediux():
    reset([Resp(200)])
    mc._fail_streak = 0; mc._paused_until = 0.0
    orig_fetch, orig_on = mc._fetch, mc.is_enabled
    mc.is_enabled = lambda: True
    def limited(mt, tid):
        raise mc._RateLimited("MediUX rate limit")
    mc._fetch = limited
    try:
        for tid in (101, 102, 103, 104):
            assert mc._get_sets("movie", tid, force=True, strict=True) is None
        assert mc._fail_streak == 0 and mc._paused_until == 0.0
    finally:
        mc._fetch, mc.is_enabled = orig_fetch, orig_on


if __name__ == "__main__":
    _harness.run([test_same_request_is_reused, test_user_agent_names_simposter, test_etag_round_trip,
                  test_long_429_holds_every_request, test_short_429_waits_then_carries_on,
                  test_rate_limit_does_not_pause_mediux])
