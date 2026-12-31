"""v2.2.0-beta.14: a show's title cards go out faster. render_cards keeps a
few cards in flight (the next ones are drawn while earlier ones upload),
sends each card to every server at the same time (at most two uploads per
server), and makes the upload file once per card. Counts, errors, History and
the first card sent come out in episode order, as before. Servers, TMDb and
drawing are faked."""
import threading
import time
import _harness
from _harness import db
from fastapi.testclient import TestClient

N_EPS = 6


def _setup(servers, send, eps=N_EPS):
    """A show with `eps` episodes in season 1 on every server in `servers`.
    send(server_id, key) is the fake upload."""
    from backend import title_cards as tc, batch_art
    from backend.main import app
    c = TestClient(app)
    c.post("/api/presets/titlecard-new", json={"name": "speed"})
    pid = next(p["id"] for p in c.get("/api/title-cards/batch-presets").json()["presets"] if p["name"] == "speed")
    copies = [{"server_id": sid, "rating_key": f"show-{sid}", "library_id": "L", "title": "Show", "year": 2020,
               "type": "plex" if sid == "plex-1" else "jellyfin"} for sid in servers]
    tc._able_copies = lambda *a: ("g1", copies, copies)
    tc.episodes = lambda sid, key, refresh=False: [
        {"key": f"{sid}-{e}", "season": 1, "episode": e, "title": f"Ep {e}"} for e in range(1, eps + 1)]
    batch_art._images = lambda tmdb, tv: {"backdrops": [{"url": "https://x/backdrop.jpg"}], "logos": []}
    tc._season_episodes = lambda tmdb, s: {}
    tc.season_name_of = lambda tmdb, s: ""
    tc.design_card = lambda opts, bg, logo, title, year, sn, en, ep_title, season_name="": f"card-{en}".encode()
    tc._send = lambda t, sid, key, data, origin=None: send(sid, key)
    tc._record_stamps = lambda copies: None
    return tc, pid


def test_every_server_gets_every_card_and_one_failing_server_stops_nothing():
    calls, lock = [], threading.Lock()

    def send(sid, key):
        with lock:
            calls.append((sid, key))
        if sid == "silo":
            raise RuntimeError("Silo is down")
    tc, pid = _setup(["plex-1", "jf", "silo"], send)
    seen = []
    res = tc.render_cards("plex-1", "L", 88, None, pid, progress=lambda d, t: seen.append((d, t)))
    assert res["sent"] == N_EPS and res["total"] == N_EPS, res
    assert sorted(calls) == sorted((s, f"{s}-{e}") for s in ("plex-1", "jf", "silo") for e in range(1, N_EPS + 1)), calls
    assert sorted(res["servers"]) == ["jf", "plex-1"], res["servers"]
    # One error per episode for the server that failed, in episode order.
    assert res["errors"] == [f"S01E{e:02d} on silo: Silo is down" for e in range(1, N_EPS + 1)], res["errors"]
    assert res["pairs"] == [(1, e) for e in range(1, N_EPS + 1)], res["pairs"]
    assert seen == [(d, N_EPS) for d in range(1, N_EPS + 1)], seen
    assert res["preview"] == b"card-1", res["preview"]
    # History: one line per server the cards went to, none for the failing one.
    with db.get_db() as conn:
        rows = conn.execute("SELECT server_id, detail FROM poster_history WHERE action = 'title_cards_sent'").fetchall()
    assert sorted(r["server_id"] for r in rows) == ["jf", "plex-1"], [dict(r) for r in rows]
    assert all(r["detail"].startswith(f"{N_EPS} title cards made with") for r in rows), [dict(r) for r in rows]


def test_cards_are_drawn_and_sent_side_by_side_and_kept_in_order():
    now, peak, lock = {}, {}, threading.Lock()

    def send(sid, key):
        with lock:
            now[sid] = now.get(sid, 0) + 1
            peak[sid] = max(peak.get(sid, 0), now[sid])
        # The first episode is the slowest: later ones finish first.
        time.sleep(0.4 if key.endswith("-1") else 0.15)
        with lock:
            now[sid] -= 1
    tc, pid = _setup(["plex-1", "jf"], send)
    t0 = time.monotonic()
    res = tc.render_cards("plex-1", "L", 88, None, pid)
    took = time.monotonic() - t0
    # One after another this is 0.4*2 + 0.15*2*5 = 2.3 s.
    assert took < 1.6, took
    assert res["sent"] == N_EPS and not res["errors"], res
    assert res["pairs"] == [(1, e) for e in range(1, N_EPS + 1)], res["pairs"]
    assert res["preview"] == b"card-1", res["preview"]
    assert all(1 <= p <= tc._SENDS_PER_SERVER for p in peak.values()), peak
    assert max(peak.values()) == tc._SENDS_PER_SERVER, peak  # really in parallel


def test_a_card_that_fails_to_draw_is_counted_and_the_rest_go():
    sent = []
    tc, pid = _setup(["jf"], lambda sid, key: sent.append(key))
    keep = tc.design_card

    def draw(opts, bg, logo, title, year, sn, en, ep_title, season_name=""):
        if en == 3:
            raise ValueError("bad still")
        return keep(opts, bg, logo, title, year, sn, en, ep_title, season_name)
    tc.design_card = draw
    res = tc.render_cards("jf", "L", 88, None, pid)
    assert res["sent"] == N_EPS - 1 and res["errors"] == ["S01E03: bad still"], res
    assert sorted(sent) == sorted(f"jf-{e}" for e in range(1, N_EPS + 1) if e != 3), sent


def test_send_to_all_reports_each_server():
    from backend import title_cards as tc
    targets = [({"server_id": "a"}, {"key": 1}), ({"server_id": "b"}, {"key": 2}), ({"server_id": "c"}, {"key": 3})]
    got = []

    def send(c, ep):
        got.append(c["server_id"])
        if c["server_id"] == "b":
            err = RuntimeError("x")
            err.detail = "HTTP 500"
            raise err
    went, errors = tc._send_to_all(targets, send, "S01E01")
    assert went == ["a", "c"] and errors == ["S01E01 on b: HTTP 500"], (went, errors)
    assert sorted(got) == ["a", "b", "c"]


def test_upload_file_is_made_once_per_card():
    from backend import title_cards as tc
    tc._encode_memo.clear()
    made = []

    def encode(data, for_plex=True):
        made.append(data)
        time.sleep(0.05)
        return b"png:" + data, "image/png"
    out = []
    threads = [threading.Thread(target=lambda p=p: out.append(tc._encoded(b"same card", p, encode))) for p in (True, False)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert made == [b"same card"], made  # the second server waited for the first one's file
    assert out == [(b"png:same card", "image/png")] * 2, out
    tc._encoded(b"other card", True, encode)
    assert made == [b"same card", b"other card"], made
    # A changed title card upload setting makes the file again (v2.2.0-beta.18:
    # title cards have their own, apart from posters' serverUploadFormat).
    db.save_ui_settings({**(db.get_ui_settings() or {}), "imageQuality": {"titleCardUploadFormat": "png", "jpgQuality": 95}})
    tc._encoded(b"same card", True, encode)
    assert made[-1] == b"same card" and len(made) == 3, made


def test_upload_file_is_made_again_after_a_failed_encode():
    from backend import title_cards as tc
    tc._encode_memo.clear()
    calls = []

    def bad(data, for_plex=True):
        calls.append(1)
        raise RuntimeError("boom")
    try:
        tc._encoded(b"x", True, bad)
        assert False, "should raise"
    except RuntimeError:
        pass
    good = tc._encoded(b"x", True, lambda d, for_plex=True: (b"ok", "image/png"))
    assert good == (b"ok", "image/png") and calls == [1], (good, calls)


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
