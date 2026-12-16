"""v1.9.29: a followed title card changed on a server is noticed after a scan
(by the server's change stamp, then the image), and Silo takes title cards as
episode stills."""
import io
import _harness
from PIL import Image
from backend import database as db, mediux_client, custom_posters, poster_mode, poster_drift
from backend import mediux_follow as mf, title_cards as tc
from backend.media_server import registry
from backend.media_server.silo_client import SiloClient

SENT = []
EPS = {}
ON_SERVER = {}


def img(color):
    b = io.BytesIO()
    Image.new("RGB", (320, 180), color).save(b, "JPEG")
    return b.getvalue()


IMAGES = {"https://img.mediux.io/a.jpg": img((200, 30, 30)), "https://img.mediux.io/b.jpg": img((30, 200, 30))}


def card(i):
    return {"url": f"https://img.mediux.io/{i}.jpg", "thumb": f"t{i}", "image_id": i}


def setup(action="list"):
    SENT.clear(); EPS.clear(); ON_SERVER.clear()
    poster_drift._pending.clear(); poster_drift._scan_found.clear()
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Show',2020,1399,121361)")
        c.commit()
    poster_mode.group_id_for = lambda s, l, m: "group-tv-2"
    custom_posters.group_members = lambda s, l, m: ("group-tv-2", [("plex-1", "2")])
    custom_posters.download = lambda url, force=False: IMAGES[url]
    mf._server_type = lambda sid: "plex"
    mf.schedule_check = lambda: True
    registry.get_server_label = lambda sid: "Plex"
    poster_drift.get_action = lambda: action
    tc.episodes = lambda sid, key, refresh=False: [dict(e) for e in EPS.get(sid, [])]
    tc.current_thumb = lambda sid, item, refresh=False: ON_SERVER.get(item)

    def send(typ, sid, item, data, origin=None):
        SENT.append((item, data))
        ON_SERVER[item] = data
        tc._remember_sent(sid, item, data)
        for e in EPS[sid]:   # the server's stamp moves on every upload
            if e["key"] == item:
                e["stamp"] = (e.get("stamp") or "s") + "+"
    tc._send = send
    sets = [{"set_id": "9", "creator": "bob", "poster": None, "backdrop": None, "logo": None,
             "square_art": None, "thumb": None, "season_posters": {}, "title_cards": {1: {1: card("a")}}}]
    mediux_client._write_cache("show", 1399, sets)
    mediux_client.get_show_sets = lambda t: mediux_client.cached_show_sets(t)
    EPS["plex-1"] = [{"key": "p11", "season": 1, "episode": 1, "stamp": "s0"}]
    res = tc.import_cards("plex-1", "2", 1399, None, "9")
    assert len(SENT) == 1, res
    assert tc._sent_rows("plex-1")["p11"]["stamp"] == "s0+"   # recorded just after the send
    SENT.clear()


def change_on_server(data, stamp):
    ON_SERVER["p11"] = data
    EPS["plex-1"][0]["stamp"] = stamp


def test_unchanged_stamp_costs_nothing():
    setup()
    looked = []
    tc.current_thumb = lambda sid, item, refresh=False: looked.append(item)
    out = tc.check_changed()
    assert out == {"changed": [], "resent": 0} and not looked


def test_reencoded_same_card_is_not_reported():
    setup()
    change_on_server(IMAGES["https://img.mediux.io/a.jpg"], "s9")
    assert tc.check_changed()["changed"] == []
    assert tc._sent_rows("plex-1")["p11"]["stamp"] == "s9"
    assert not tc.changed_cards("plex-1")


def test_changed_card_is_listed_once_and_shown():
    setup("notify")
    change_on_server(IMAGES["https://img.mediux.io/b.jpg"], "s9")
    out = tc.check_changed()
    assert out["changed"] == ["Show S01E01 (Plex)"], out
    assert tc.changed_cards("plex-1") == {"p11"}
    assert len(poster_drift._pending) == 1 and poster_drift._pending[0]["asset_type"] == "title card"
    assert not SENT
    # Changed again: still listed, no second notification
    change_on_server(img((10, 10, 200)), "s10")
    tc.check_changed()
    assert len(poster_drift._pending) == 1
    # The title window shows it
    tc.episodes = lambda sid, key, refresh=False: [dict(e) for e in EPS.get(sid, [])]
    tc._able_copies = lambda *a: ("group-tv-2", [{"server_id": "plex-1", "rating_key": "tv-p", "type": "plex"}],
                                  [{"server_id": "plex-1", "rating_key": "tv-p", "type": "plex"}])
    ep = tc.server_cards("plex-1", "2", 1399, None)["seasons"][0]["episodes"][0]
    assert ep["changed_on"] == ["Plex"], ep


def test_resend_puts_followed_card_back():
    setup("resend")
    change_on_server(IMAGES["https://img.mediux.io/b.jpg"], "s9")
    out = tc.check_changed()
    assert out["resent"] == 1 and SENT == [("p11", IMAGES["https://img.mediux.io/a.jpg"])], out
    assert not tc.changed_cards("plex-1")   # sent again: no longer changed
    assert poster_drift._pending[0]["resent"] is True


def test_off_does_nothing():
    setup("off")
    change_on_server(IMAGES["https://img.mediux.io/b.jpg"], "s9")
    assert tc.check_changed() == {"changed": [], "resent": 0}
    assert not tc.changed_cards("plex-1")


class FakeSilo(SiloClient):
    def __init__(self, stills=True):
        super().__init__("silo-1", "http://silo", "k")
        self.stills = stills
        self.calls = []

    def _get(self, path, params=None, profile=False):
        self.calls.append(path)
        if path == "/admin/catalog/capabilities":
            return {"episode_stills": self.stills}
        return {"items": [
            {"content_id": "e1", "season_number": 1, "episode_number": 1, "title": "Pilot",
             "still_url": "http://s3/e1", "still_thumbhash": "h1", "still_is_episode_still": True},
            {"content_id": "e2", "season_number": 1, "episode_number": 2, "title": "Two",
             "still_url": "http://s3/series", "still_thumbhash": "hs", "still_is_episode_still": False},
            {"content_id": "../x", "season_number": 1, "episode_number": 3}]}

    def _seasons(self, series_key):
        return [{"index": 1}]


def test_silo_lists_episodes_with_stamps():
    c = FakeSilo()
    eps = c.list_episodes("s1")
    assert eps == [{"key": "e1", "season": 1, "episode": 1, "title": "Pilot", "stamp": "h1"},
                   {"key": "e2", "season": 1, "episode": 2, "title": "Two", "stamp": None}], eps
    assert c.supports_episode_stills() and not FakeSilo(stills=False).supports_episode_stills()


def test_silo_is_able_only_with_stills_and_gets_a_still():
    tc._silo_ok.clear()
    tc._able_copies = _real_able
    clients = {"silo-1": FakeSilo(stills=False), "silo-2": FakeSilo(stills=True)}
    tc._client = lambda sid: clients[sid]
    mf._copies = lambda *a: ("g", [{"server_id": "silo-1", "rating_key": "a"}, {"server_id": "silo-2", "rating_key": "b"}])
    mf._server_type = lambda sid: "silo"
    _g, copies, able = tc._able_copies("silo-1", "2", 1399, None)
    assert [c["server_id"] for c in able] == ["silo-2"], able
    up = []
    clients["silo-2"].upload_episode_still = lambda item, data, ctype: up.append((item, ctype))
    clients["silo-2"].upload_image = lambda *a: up.append("poster!")
    from backend.api import save
    save.normalize_backdrop_for_plex = lambda data, for_plex=False: (data, "image/jpeg")
    tc._send = _real_send
    tc._send("silo", "silo-2", "e1", img((1, 2, 3)))
    assert up == [("e1", "image/jpeg")], up


_real_send = tc._send
_real_able = tc._able_copies

if __name__ == "__main__":
    _harness.run([test_unchanged_stamp_costs_nothing, test_reencoded_same_card_is_not_reported,
                  test_changed_card_is_listed_once_and_shown, test_resend_puts_followed_card_back,
                  test_off_does_nothing, test_silo_lists_episodes_with_stamps,
                  test_silo_is_able_only_with_stills_and_gets_a_still])
