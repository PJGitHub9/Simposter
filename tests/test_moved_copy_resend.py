"""v2.3.0-beta.21: a followed MediUX poster that the plan didn't send itself is
sent again by Fix and "Preview and send", and a title the server lists under a
new id is found by the scan cache and gets its poster with overlays again."""
import _harness
from _harness import db
import test_mediux_first as t
from backend import mediux_follow as mf, mediux_first as mx, overlay_check, overlay_refresh as orf

OV = {"template_id": "uniformlogo", "preset_id": "pj", "source": "library"}


def _followed(creator, sid, with_overlays=True):
    mf.follow(t.GID, "tv", "tmdb:1399", "poster", -1, sid, creator, f"{creator}-p", with_overlays, "Ted Lasso")


def test_fix_sends_a_followed_poster_the_plan_did_not_send():
    t.setup([t.show_set("A", "willtong93")], seasons=(), mode="mediux_overlay")
    mx.overlay_preset = lambda *a, **k: dict(OV)
    _followed("willtong93", "A")
    assert mx._pieces(t.GID, "tv", "tmdb:1399").get(-1) is None
    mx.refresh(t.GID, "tv", 1399, 383203)
    assert t.SENT == [], "a normal check sends nothing again"
    out = mx.refresh(t.GID, "tv", 1399, 383203, resend=True)
    assert t.SENT == [("willtong93", [-1], True)], (t.SENT, out)


def test_fix_keeps_the_set_that_is_followed():
    # The second of two sets by the same creator.
    t.setup([t.show_set("A", "willtong93"), t.show_set("B", "willtong93")], seasons=(), mode="mediux_overlay")
    mx.overlay_preset = lambda *a, **k: dict(OV)
    _followed("willtong93", "B")
    mx.refresh(t.GID, "tv", 1399, 383203, resend=True)
    row = [r for r in mf.list_for_item(t.GID, "tv", "tmdb:1399") if r["piece"] == "poster"][0]
    assert str(row["set_id"]) == "B" and len(t.SENT) == 1, (row, t.SENT)


def test_stopped_posters_stay_stopped():
    t.setup([t.show_set("A", "willtong93")], seasons=(), mode="mediux_overlay")
    mx.overlay_preset = lambda *a, **k: dict(OV)
    _followed("willtong93", "A")
    mf.drop(t.GID, "tv", "tmdb:1399", "poster", -1, reason="Stopped by you")
    mx.refresh(t.GID, "tv", 1399, 383203, resend=True)
    assert t.SENT == []


def _state(key, tmdb, mt="tv", lib="2", **kw):
    db.upsert_overlay_state({"server_id": "plex-1", "rating_key": key, "season_index": None, "media_type": mt,
                             "library_id": lib, "tmdb_id": tmdb, "title": f"T{tmdb}", "year": 2027,
                             "meta_rating_key": key, "template_id": "uniformlogo", "preset_id": "pj",
                             "options": {"overlay_config_ids": ["x"]}, "summary": [], "signature": "s", **kw})


def _cache(key, tmdb, lib="2"):
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id) VALUES (?,?,?,?,2027,?)",
                  (key, "plex-1", lib, f"T{tmdb}", tmdb))
        c.commit()


def test_new_id_is_picked_up_and_sent_once():
    pairs = [("plex-1", "2")]
    _state("old1", 501); _cache("new1", 501)                       # re-added
    _state("here", 502); _cache("here", 502)                       # untouched
    _state("gone", 503)                                            # not back (or the scan missed it)
    _state("old4", 504); _cache("new4", 504)                       # re-added, then a poster sent by hand
    db.poster_already_sent = lambda sid, rk: rk == "new4"
    assert orf.park_moved(pairs) == 1
    restored = orf.restore_parked(pairs)
    keys = {s["rating_key"] for s in db.get_overlay_states(pairs)}
    assert keys == {"new1", "here", "gone", "old4"}, keys
    st = db.get_overlay_state("plex-1", "new1", None)
    assert orf.state_key(st) in restored
    # A look without sending, or a run for other titles, must not lose the send.
    assert st["options"].get("_restored"), st["options"]
    assert "_restored" not in orf._fresh_options(st)
    assert orf.park_moved(pairs) == 0


def test_reason_says_the_copy_got_nothing():
    base = dict(mode="mediux_overlay", reason="library default", set_by=None,
                rule_plan=("mediux_overlay", "library default"), follow=None, src="mediux_set", poster_ov=None, mx_piece=None)
    assert overlay_check.status(**base)["code"] == "no_overlays"
    s = overlay_check.status(**base, sent=False)
    assert s["code"] == "not_sent", s


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
