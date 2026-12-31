"""v2.3.0-beta.14: a new backdrop replaces the old ones on Jellyfin and Emby,
records of removed titles are cleaned up, pictures of designs, one shape for
every notification, Batch Edit with the titles first, and calmer pages."""
import io
from pathlib import Path
from unittest import mock

import _harness
from _harness import db
from backend.api import cleanup, design_pictures, notifications
from backend.media_server import jellyfin_client as jc
from backend.media_server.base import ImageType

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def read(p):
    return (SRC / p).read_text(encoding="utf-8")


class Server:
    """A Jellyfin that keeps backdrops in a list: a new one goes to the end."""
    def __init__(self, images, fail_upload=False, lost=False):
        self.images, self.fail_upload, self.lost = list(images), fail_upload, lost

    def answer(self, code=200, body=None):
        r = mock.Mock(status_code=code, ok=code < 400, text="", content=b"")
        r.json.return_value = body if body is not None else []
        if code >= 400:
            r.raise_for_status.side_effect = jc.requests.HTTPError(str(code), response=r)
        return r

    def get(self, url, **kw):
        if url.endswith("/Images"):
            return self.answer(body=[{"ImageType": "Backdrop", "ImageIndex": i} for i in range(len(self.images))]
                               + [{"ImageType": "Primary"}])
        return self.answer(body={})

    def post(self, url, params=None, **kw):
        if url.endswith("/Index"):
            a, b = int(url.split("/")[-2]), int(params["newIndex"])
            self.images[a], self.images[b] = self.images[b], self.images[a]
            return self.answer(204)
        if self.fail_upload:
            return self.answer(400)
        if not self.lost:
            self.images.append("new")
        return self.answer(204)

    def delete(self, url, **kw):
        del self.images[int(url.split("/")[-1])]
        return self.answer(204)

    def send(self, replace_all=True):
        ui = {"mediaServers": [{"id": "jf", "type": "jellyfin", "replaceAllBackdrops": replace_all}]}
        with mock.patch.multiple(jc.requests, get=self.get, post=self.post, delete=self.delete), \
                mock.patch.object(jc.time, "sleep"), mock.patch.object(db, "get_ui_settings", return_value=ui), \
                mock.patch.object(jc, "_record_art_sent"):
            jc.JellyfinClient("jf", "http://jf:8096", "k").upload_image("item", ImageType.BACKDROP, b"\xff\xd8\xff", "image/jpeg")
        return self.images


def test_new_backdrop_is_the_one_you_see():
    assert Server([]).send() == ["new"]
    assert Server(["a"]).send() == ["new"]
    assert Server(["a", "b", "c"]).send() == ["new"]
    # Off: only the first is replaced, the others stay.
    assert Server(["a", "b", "c"]).send(replace_all=False) == ["new", "b", "c"]
    assert Server(["a"]).send(replace_all=False) == ["new"]


def test_a_failed_backdrop_keeps_the_old_one():
    s = Server(["a", "b"], fail_upload=True)
    try:
        s.send()
        raise AssertionError("the failed upload was not reported")
    except jc.requests.HTTPError:
        pass
    assert s.images == ["a", "b"]
    # Accepted but not stored: nothing is deleted either.
    assert Server(["a", "b"], lost=True).send() == ["a", "b"]


def _fingerprints():
    with db.get_db() as conn:
        return {r[0] for r in conn.execute("SELECT rating_key FROM poster_fingerprints").fetchall()}


def test_records_of_removed_titles():
    with db.get_db() as conn:
        conn.execute("INSERT INTO movie_cache (rating_key, title, tmdb_id, library_id, server_id) VALUES ('here','T',5,'1','plex-1')")
        cols = [c[1] for c in conn.execute("PRAGMA table_info(poster_fingerprints)").fetchall()]
        need = [c[1] for c in conn.execute("PRAGMA table_info(poster_fingerprints)").fetchall() if c[3] and c[4] is None]
        def add(key, server, days):
            row = {c: "x" for c in need}
            row.update(rating_key=key)
            if "server_id" in cols:
                row["server_id"] = server
            names = list(row) + ["sent_at"]
            conn.execute(f"INSERT INTO poster_fingerprints ({','.join(names)}) VALUES ({','.join('?' * len(row))}, datetime('now', ?))",
                         [*row.values(), f"-{days} days"])
        add("here", "plex-1", 90)
        add("gone-old", "plex-1", 90)
        add("gone-new", "plex-1", 2)
        add("other-server", "jf-not-scanned", 90)
    want = {"gone-old"}
    got = db.get_gone_title_records()
    assert {r["row"]["rating_key"] for r in got} == want, got

    scan = cleanup.api_cleanup_scan(history_days=180)
    cat = next(c for c in scan["categories"] if c["id"] == "gone_records")
    assert cat["count"] == 1 and cat["kind"] == "rows"
    out = cleanup.api_cleanup_clean(cleanup.CleanRequest(categories=["gone_records"]))
    assert _fingerprints() == {"here", "gone-new", "other-server"}, out
    batch = cleanup.api_cleanup_list_trash()["batches"][0]
    cleanup.api_cleanup_restore(cleanup.TrashActionRequest(batch_id=batch["batch_id"]))
    assert _fingerprints() == {"here", "gone-old", "gone-new", "other-server"}
    assert "gone_records" in read("views/settings/CleanupTab.vue")


def test_an_empty_library_means_not_scanned():
    with db.get_db() as conn:
        conn.execute("DELETE FROM movie_cache")
        conn.execute("DELETE FROM tv_cache")
    assert db.get_gone_title_records() == []


def test_design_pictures_are_made_once():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1000, 1500), "red").save(buf, "JPEG")
    presets = {"uniformlogo": {"presets": [{"id": "mine", "options": {}}]}}
    request = mock.Mock(headers={})
    with mock.patch.object(design_pictures, "load_presets", return_value=presets), \
            mock.patch.object(design_pictures, "preset_hash", side_effect=["a" * 20, "a" * 20, "b" * 20]), \
            mock.patch.object(design_pictures, "_draw", return_value=buf.getvalue()) as draw:
        first = design_pictures.api_design_picture("uniformlogo", "mine", request)
        assert Image.open(first.path).size == (240, 360)
        assert design_pictures.api_design_picture("uniformlogo", "mine", request).path == first.path
        assert draw.call_count == 1
        design_pictures.api_design_picture("uniformlogo", "mine", request)   # the design changed
        assert draw.call_count == 2 and not Path(first.path).exists()
        try:
            design_pictures.api_design_picture("uniformlogo", "nope", request)
            raise AssertionError("an unknown design has a picture")
        except design_pictures.HTTPException as e:
            assert e.status_code == 404


def test_a_design_that_cannot_be_drawn_is_not_tried_on_every_visit():
    presets = {"uniformlogo": {"presets": [{"id": "bad", "options": {}}]}}
    with mock.patch.object(design_pictures, "load_presets", return_value=presets), \
            mock.patch.object(design_pictures, "preset_hash", return_value="c" * 20), \
            mock.patch.object(design_pictures, "_draw", return_value=None) as draw:
        for _ in range(2):
            try:
                design_pictures.api_design_picture("uniformlogo", "bad", mock.Mock(headers={}))
                raise AssertionError("a picture of nothing")
            except design_pictures.HTTPException as e:
                assert e.status_code == 404
        assert draw.call_count == 1


def test_every_notification_has_the_same_shape():
    embed = notifications._embed("media_mirror", "12 items copied", "", 0, [])
    assert "Media Mirror" in embed["author"]["name"] and embed["title"] == "12 items copied"
    assert notifications._plain_title("media_mirror", "12 items copied").endswith("Simposter · Media Mirror: 12 items copied")


def test_batch_edit_titles_come_first():
    for f in ("views/BatchEditView.vue", "views/TvBatchEditView.vue"):
        s = read(f)
        t = s[s.index("<template>"):]
        order = [t.index(x) for x in ('class="batch-mode"', 'class="movie-controls"', 'class="movie-grid"', "<h2>Options</h2>", "<BatchActionBar")]
        assert order == sorted(order), (f, order)
        assert "bt-run" not in t, f   # one button, in the bar
        for kept in ("sendLogos", "sendBackdrops", "sendThumbArt", "labelsToRemove", "includeLeaveAlone", "saveLocally", "PosterModeMenu"):
            assert kept in t, (f, kept)
    assert "cardsRef.value?.run()" in read("views/TvBatchEditView.vue")
    assert "<Teleport" in read("components/batch/MediuxBatchApply.vue")   # its window shows while the options are closed


def test_nothing_is_called_empty_before_it_is_known():
    assert "settings.loaded.value" in read("components/settings/LibraryGroupsTable.vue")
    p = read("components/title/TitlePoster.vue")
    assert "posterLoading" in p and "factsLoading" in p and "Nothing to show yet" not in p
    for v in ("MediaMirrorView", "OverlayRefreshView"):
        assert "const loading = ref(true)" in read(f"views/{v}.vue"), v
    left = [str(f.relative_to(SRC)) for f in (SRC / "views").glob("*View.vue") if "class=\"loading\">Loading" in f.read_text(encoding="utf-8")]
    assert left == [], left


def test_calmer_library_pages():
    assert "!!c.count" in read("components/library/useLibraryBrowser.ts")
    app = read("App.vue")
    more = app[app.index("moreTabs: ["):]
    assert "'Overlay check'" in more[:300] and "'Files and backup'" in more[:300]
    assert "'Media Mirror'" in app[:app.index("moreTabs: [")]   # stays in sight
    assert "@media (hover: none)" in read("components/movies/MovieCard.vue")


def test_animations_share_one_feel_and_can_be_off():
    css = read("assets/main.css")
    assert "--ease:" in css and "--t-in:" in css
    motion = css[css.index("Windows and pop-outs grow"):css.index("@keyframes sp-bar-grow")]
    assert "cubic-bezier(0.2, 0.8, 0.2, 1)" not in motion
    assert "motionOn()" in read("components/layout/SectionTabs.vue") and "motionOn()" in read("services/uiMotion.ts")


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
