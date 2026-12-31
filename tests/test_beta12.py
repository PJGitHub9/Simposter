"""v2.3.0-beta.12: overlays that cover each other, ids during the first scan,
setup sends that reach a server read later, and plainer words."""
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _harness
from _harness import db
from backend import item_ids, media_server, mediux_follow, overlay_only, overlay_spots, setup_later
from backend.api import first_run as first_run_api
from backend.api import notifications

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
UI = {"libraryGroups": [{"id": "g", "name": "Films", "mediaType": "movie", "members": [
    {"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jf", "libraryId": "a"}]}]}


def read(p):
    return (SRC / p).read_text()


def movie(key, server, lib, tmdb):
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES (?,?,?,?,?)",
                     (key, "T", tmdb, lib, server))


def text(id_, x, y, words="HELLO", **more):
    return {"id": id_, "name": id_.upper(), "conditions": [], "elements": [
        {"type": "text_label", "text": words, "font_size": 200, "font_color": "#ffffff",
         "position_x": x, "position_y": y, **more}]}


def test_overlaps_and_nothing():
    movie("m1", "plex-1", "1", 5)
    a, b, far, empty = text("a", .2, .1), text("b", .22, .1), text("far", .5, .9), text("e", .5, .5, "")
    out = overlay_spots.check([a, b, far, empty], "m1")
    assert [(o["a"], o["b"]) for o in out["overlaps"]] == [("a", "b")], out
    assert out["overlaps"][0]["where"].startswith("top")
    assert [n["id"] for n in out["nothing"]] == ["e"]
    # A shared stack lines them up; never a collision.
    q = [{**c, "elements": [{**c["elements"][0], "queue": "s"}]} for c in (a, b)]
    assert overlay_spots.check(q, "m1")["overlaps"] == []


def test_ids_are_asked_once_and_kept():
    movie("m2", "jf", "a", None)
    client = mock.Mock()
    client.get_item_metadata.return_value = SimpleNamespace(tmdb_id="77", tvdb_id=None, imdb_id=None)
    with mock.patch.object(media_server, "get_client", return_value=client):
        assert item_ids.find_ids("m2", False)["tmdb_id"] == 77
        n = client.get_item_metadata.call_count
        assert item_ids.find_ids("m2", False)["tmdb_id"] == 77 and client.get_item_metadata.call_count == n


def _entry(**kw):
    return {"how": "overlay", "server_id": "plex-1", "rating_key": "p9", "library_id": "1", "media_type": "movie",
            "title": "T", "tmdb_id": 9, "tvdb_id": None, "preset_id": "x", "sent_to": ["plex-1"], **kw}


def _fresh():
    db.set_setting(setup_later._KEY, "[]")
    db.save_ui_settings(UI)
    with db.get_db() as conn:
        conn.execute("DELETE FROM movie_cache")
    movie("p9", "plex-1", "1", 9)


def test_sent_once_the_other_server_is_read():
    _fresh()
    with mock.patch.object(setup_later, "check_async"), \
            mock.patch.object(overlay_only, "apply_for_item", return_value={"status": "ok"}) as send:
        assert setup_later.add(_entry(sent_to=["plex-1", "jf"])) == []  # everyone had it
        assert setup_later.add(_entry()) == ["jf"]
        assert setup_later.check() == 0 and not send.called  # Jellyfin not read yet
        db.save_ui_settings(UI)  # Finish saves Settings, which must not lose it
        movie("j9", "jf", "a", 9)
        assert setup_later.check() == 1
        assert send.call_args.args[:2] == ("jf", "j9")
        assert setup_later.check() == 0 and send.call_count == 1  # never twice, never to Plex again


def test_saving_settings_keeps_the_first_scans_left():
    from backend.api.media_server import _INITIAL_SCANS_KEY
    db.set_setting(_INITIAL_SCANS_KEY, "x")
    db.save_ui_settings(UI)
    assert db.get_setting(_INITIAL_SCANS_KEY) == "x"


def _jpg(size=(1280, 720), fmt="JPEG"):
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.effect_noise(size, 40).convert("RGB").save(b, fmt)
    return b.getvalue()


class smaller_images:
    """The setting on or off, with MediUX's answers faked."""
    def __init__(self, on, has_jpg=True):
        from backend import custom_posters
        self.small, self.big, self.asked = _jpg(), _jpg((640, 360), "PNG"), []

        def download(url, force=False):
            self.asked.append(url)
            if "/assets/jpg/" in url:
                if not has_jpg:
                    raise ValueError("the link answered HTTP 404")
                return self.small
            return self.big
        self.patches = [mock.patch.object(custom_posters, "download", download),
                        mock.patch.object(db, "get_ui_settings", lambda *a, **k: {"mediux": {"optimizedImages": on}})]

    def __enter__(self):
        [p.start() for p in self.patches]
        return self

    def __exit__(self, *a):
        [p.stop() for p in self.patches]


MX = "https://img.mediux.io/assets/original/abc-1.png"


def test_smaller_mediux_images():
    from backend import custom_posters as cp
    from backend.api import save
    from backend.schemas import MediuxSettings
    assert MediuxSettings().optimizedImages is False
    with smaller_images(False) as f:
        assert cp.mediux_send(MX) == f.big and f.asked == [MX]
    with smaller_images(True, has_jpg=False) as f:
        assert cp.mediux_send(MX) == f.big  # MediUX has no JPG of it
    with smaller_images(True) as f:
        got = cp.mediux_send(MX)
        assert got == f.small
        # Each upload encoder leaves it alone, also with uploads set to PNG.
        for out in (cp._encode(got, "plex-1"), save.normalize_backdrop_for_plex(got),
                    save.encode_title_card_for_upload(got)):
            assert out == (f.small, "image/jpeg")
        for url in (MX.replace(".png", ".svg"), "https://image.tmdb.org/t/p/original/x.jpg"):
            assert cp.optimized(url) is None


def test_overlays_and_logos_keep_the_original():
    from backend import title_card_overlays as tco, title_cards
    with smaller_images(True) as f:
        with mock.patch.object(tco, "preset_lists", lambda p: (["o"], [])):
            assert title_cards._set_card(MX, "p") == f.big
        assert title_cards._set_card(MX, None) == f.small
        for piece, want in (("logo", f.big), ("backdrop", f.small)):
            sent = []
            with mock.patch.object(mediux_follow, "_send_art", lambda c, p, d: sent.append(d)), \
                    mock.patch.object(mediux_follow, "_server_type", lambda s: "plex"), mock.patch.object(mediux_follow, "follow"):
                assert mediux_follow._import_art("g", "movie", "tmdb:1", [{"server_id": "plex-1", "rating_key": "1"}],
                                                 piece, {"url": MX, "image_id": "abc-1"}, "1", "x", "T", [], [], [])
            assert sent == [want], piece
        with mock.patch.object(overlay_only, "apply_for_title", return_value={"results": []}), \
                mock.patch("backend.custom_posters.store"), mock.patch("backend.poster_mode.set_manual"):
            mediux_follow._import_posters("g", "movie", 1, None, "tmdb:1", [{"server_id": "plex-1", "rating_key": "1"}],
                                          {-1: {"url": MX}}, "1", "x", True, "T", 2020, [], [])
        assert f.asked[-1] == MX


def test_smaller_images_switch():
    s = read("components/settings/ArtworkSources.vue")
    assert 'data-setting="Smaller MediUX images"' in s and '!isKey(id) && mediuxOn"' in s
    assert "optimizedImages: !!data.mediux?.optimizedImages" in read("stores/settings.ts")


def test_a_change_in_the_meantime_wins():
    from backend import poster_mode
    for case in ("sent", "plan"):
        _fresh()
        with mock.patch.object(setup_later, "check_async"), \
                mock.patch.object(overlay_only, "apply_for_item", return_value={"status": "ok"}) as send:
            assert setup_later.add(_entry()) == ["jf"]
            movie("j9", "jf", "a", 9)
            other = (mock.patch.object(db, "poster_already_sent", return_value=True) if case == "sent"
                     else mock.patch.object(poster_mode, "effective_for_item", return_value=("leave_alone", "you")))
            with other:
                assert setup_later.check() == 0
            assert not send.called and setup_later._load() == [], case


def test_mediux_goes_to_that_server_only():
    _fresh()
    with mock.patch.object(setup_later, "check_async"), \
            mock.patch.object(mediux_follow, "import_set", return_value={"sent": ["poster"], "errors": []}) as imp:
        # The scan hadn't read the title's id when it was sent: it's looked up.
        req = first_run_api.SendLater(**{**_entry(how="mediux"), "set_id": "s1", "with_overlays": True, "tmdb_id": None})
        assert first_run_api.api_first_run_send_later(req) == {"waiting": ["jf"]}
        movie("j9", "jf", "a", 9)
        assert setup_later.check() == 1
    assert imp.call_args.kwargs["only_servers"] == ["jf"]


def test_whole_mediux_poster_in_words():
    say = notifications._action_sentence
    assert say("overlay_only_sent", "poster", "plex-1", None, "mediux_first").startswith("MediUX poster with overlays sent")
    assert say("overlay_only_sent", "poster", "plex-1", None, "manual").startswith("Overlays applied")


def test_screens():
    step = read("components/onboarding/PlanStep.vue")
    assert "=== 'poster'" in step and "proxy-image" in step and "OverlayCheckNote" in step
    assert "OverlayCheckNote" in read("components/presets/PresetEditForm.vue")
    assert "useBottomBar(bar)" in read("components/library/SelectionBar.vue")
    assert "'labels', 'refresh', 'extras'" in read("components/home/FinishSetup.vue")
    assert "No titles match yet" in read("components/settings/PosterModeRules.vue")
    win = read("components/title/TitleWindow.vue")
    assert "/api/title-ids" in win and "Re-check now" not in win
    for v in ("MoviesView", "TvShowsView"):
        assert "notHere" in read(f"views/{v}.vue")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
