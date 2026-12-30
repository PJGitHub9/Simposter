"""v2.3.0-beta.4: what the app says about fallbacks, retries and plans is what happens."""
import _harness
from _harness import db
from PIL import Image
from backend import design_preset, mediux_ranking, poster_mode, poster_plan, retry_queue, scheduler, tmdb_client
from backend.api import batch as batch_api, batch_movie, system
from backend.schemas import MovieBatchRequest


class swap:
    """Replace attributes for one test: swap(module, name=value)."""
    def __init__(self, obj, **kw):
        self.obj, self.kw = obj, kw

    def __enter__(self):
        self.old = {k: getattr(self.obj, k) for k in self.kw}
        for k, v in self.kw.items():
            setattr(self.obj, k, v)

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(self.obj, k, v)


def test_leaving_the_current_poster_is_tried_again():
    text_only = [{"url": "http://x/t.jpg", "has_text": True, "language": "en", "source": "tmdb"}]
    logo = [{"url": "http://x/l.png", "language": "en", "source": "tmdb", "color": "white"}]
    opts = {"poster_filter": "textless", "logo_mode": "white", "fallbackPosterAction": "skip"}
    req = MovieBatchRequest(rating_keys=["42"], template_id="uniformlogo", preset_id="p", send_to_plex=False,
                            library_id="1", options=opts)
    with swap(batch_movie, get_movie_details=lambda t: {"title": "The Matrix", "year": 1999, "original_language": "en"},
              get_images_for_movie=lambda t, l=None: {"posters": text_only, "logos": logo, "backdrops": []},
              render_with_overlay_cache=lambda *a, **k: Image.new("RGB", (100, 150))), \
            swap(db, get_ids_for_rating_key=lambda rk: (603, None), get_server_id_for_rating_key=lambda rk: "plex-1"), \
            swap(tmdb_client, has_key=lambda: True):
        r = batch_movie._process_single_movie(0, "42", req, opts, "textless", "white", "white", "use_next", "en", {}, source="webhook")
    assert r["status"] == "skipped_no_poster" and retry_queue.nothing_to_draw(r) and retry_queue.updates_queue(r), r
    said = retry_queue.queue_no_poster(r, enabled=True, media_type="movie", rating_key="42", library_id="1",
                                       template_id="uniformlogo", preset_id="p", title="The Matrix", log_tag="[T]")
    assert said == "queued" and db.get_retry_queue()[0]["title"] == "The Matrix"
    # Skipped for any other reason: nothing to wait for.
    assert not retry_queue.nothing_to_draw({"status": "skipped_existing"}) and not retry_queue.nothing_to_draw({"status": "ok"})


def _library(**kw):
    ui = db.get_ui_settings() or {}
    ui["libraryGroups"] = [{"id": "g", "name": "Lib", "mediaType": kw.pop("mt", "movie"),
                            "members": [{"serverId": "jellyfin-1", "libraryId": "L1"}],
                            "autoGenerateTemplateId": "uniformlogo", **kw}]
    ui["automation"] = {**(ui.get("automation") or {}), "retryUntilTemplateMet": True}
    db.save_ui_settings(ui)


def _queue(rk, preset, mt="movie"):
    retry_queue.apply_result({"status": "ok", "needs_retry": True, "retry_reason": "poster_fallback"}, media_type=mt,
                             rating_key=rk, library_id="L1", template_id="uniformlogo", preset_id=preset,
                             title=rk, log_tag="[T]")


def test_a_waiting_title_follows_the_librarys_design():
    got = {}
    with swap(design_preset, _exists=lambda t, p: True), swap(poster_mode, gate=lambda *a, **k: "full"), \
            swap(db, get_server_id_for_rating_key=lambda rk: "jellyfin-1"), \
            swap(mediux_ranking, _is_creator_only=lambda i: False, after_retry=lambda *a: True), \
            swap(batch_api, process_single_movie_poster=lambda **k: got.update({k["rating_key"]: k["preset_id"]}) or {"status": "ok", "needs_retry": False}):
        _library(autoGeneratePresetId="old")
        _queue("plan", "old")
        _queue("picked", "mine")  # a Batch Edit with another design
        _library(autoGeneratePresetId="new")
        scheduler._run_poster_retry()
    assert got == {"plan": "new", "picked": "mine"}, got


def test_a_retry_leaves_season_posters_the_library_keeps():
    got = []
    with swap(design_preset, _exists=lambda t, p: True), swap(poster_mode, gate=lambda *a, **k: "full"), \
            swap(db, get_server_id_for_rating_key=lambda rk: "jellyfin-1"), \
            swap(mediux_ranking, _is_creator_only=lambda i: False, after_retry=lambda *a: True), \
            swap(batch_api, process_single_tv_show_poster=lambda **k: got.append(k["include_seasons"]) or {"status": "ok", "results": [{}]}):
        for source in ("server", None):
            _library(mt="tv", autoGeneratePresetId="p", seasonSource=source)
            _queue("77", "p", "tv")
            scheduler._run_poster_retry()
    assert got == [False, True], got


def test_the_plan_names_a_boxset_that_sends_the_poster():
    from backend import mediux_boxset
    with swap(mediux_boxset, claims=lambda g, m, t: "The Matrix" if str(t) == "603" else None):
        now = poster_plan._now({"poster": "design"}, "1", "g", "movie", "tmdb:603")
        assert now and "The Matrix boxset you follow sends" in now["text"], now
        assert poster_plan._now({"poster": "design"}, "1", "g", "movie", "tmdb:1") is None


def test_raw_log_lines_are_one_row():
    groups = [{"key": f"k{i}", "level": "error", "title": f"[X] raw {i}", "count": 2, "help": "", "last": "2026-01-01 10:00:00"} for i in range(4)]
    groups.append(dict(groups[0], key="u", title="Upload failed", help="Check the server."))
    with swap(system._log_cache, get=lambda *a, **k: groups):
        rows = [i for i in system.api_system_health()["items"] if i["id"].startswith("log:")]
    assert [r["title"] for r in rows] == ["Upload failed", "4 other kinds of error in today's log"], rows
    assert rows[1]["level"] == "info"


_harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
