"""v2.1.4: a title with no poster art on TMDb/Fanart yet logged "will retry" but was
never queued, so nothing ever tried it again. Its result now carries needs_retry
with reason "no_poster", batch/webhook/auto-generate queue it, and the retry job
keeps it until art exists."""
import _harness
from backend import database as db, retry_queue, mediux_ranking, scheduler
from backend.api import batch_movie
from backend.schemas import MovieBatchRequest
from backend.tmdb_render import NoPosterAvailableError


def _row(rk):
    with db.get_db() as conn:
        r = conn.execute("SELECT * FROM poster_retry_queue WHERE rating_key=?", (rk,)).fetchone()
    return dict(r) if r else None


def _no_poster_result():
    """What _process_single_movie returns when no art exists (the real code path)."""
    from backend import tmdb_client
    old = (db.get_server_id_for_rating_key, db.get_ids_for_rating_key, batch_movie.get_movie_details)
    old_has_key = tmdb_client.has_key
    tmdb_client.has_key = lambda: True  # v2.1.15: without a key, batch draws on the server's poster

    def no_art(_tmdb):
        raise NoPosterAvailableError("No valid poster found (even after fallback).")
    db.get_server_id_for_rating_key = lambda rk: "plex-1"
    db.get_ids_for_rating_key = lambda rk: (603, None)
    batch_movie.get_movie_details = no_art
    try:
        req = MovieBatchRequest(rating_keys=["42"], template_id="uniformlogo", preset_id="p",
                                send_to_plex=True, library_id="1", options={})
        return batch_movie._process_single_movie(0, "42", req, {}, "all", "first", "first", "", "en", {},
                                                 source="webhook")
    finally:
        db.get_server_id_for_rating_key, db.get_ids_for_rating_key, batch_movie.get_movie_details = old
        tmdb_client.has_key = old_has_key


def test_no_poster_result_asks_for_a_retry():
    r = _no_poster_result()
    assert r["status"] == "no_poster_available", r
    assert r["needs_retry"] is True and r["retry_reason"] == db.RETRY_REASON_NO_POSTER
    assert retry_queue.updates_queue(r) and retry_queue.updates_queue({"status": "ok"})
    assert not retry_queue.updates_queue({"status": "error"})


def test_queued_when_retry_is_on_and_not_when_off():
    r = _no_poster_result()
    kw = dict(media_type="movie", rating_key="42", library_id="1", template_id="uniformlogo",
              preset_id="p", title="The Matrix", log_tag="[T]")
    assert retry_queue.queue_no_poster(r, enabled=False, **kw) == "unchanged"
    assert _row("42") is None
    assert retry_queue.queue_no_poster(r, enabled=True, **kw) == "queued"
    row = _row("42")
    assert row["status"] == "pending" and row["reason"] == "no_poster", row


def _retry_job_with(result):
    """Run the real retry job once, with the render replaced by ``result``."""
    from backend.api import batch as batch_api, ui_settings
    old = (batch_api.process_single_movie_poster, db.get_ui_settings, scheduler._plex_item_exists)
    batch_api.process_single_movie_poster = lambda **k: result
    db.get_ui_settings = lambda: {"automation": {"retryUntilTemplateMet": True}}
    scheduler._plex_item_exists = lambda rk: True
    try:
        from backend import poster_mode
        old_gate = poster_mode.gate
        poster_mode.gate = lambda *a, **k: "full"
        try:
            scheduler._run_poster_retry()
        finally:
            poster_mode.gate = old_gate
    finally:
        batch_api.process_single_movie_poster, db.get_ui_settings, scheduler._plex_item_exists = old


def _queue_42():
    retry_queue.apply_result(_no_poster_result(), media_type="movie", rating_key="42", library_id="1",
                             template_id="uniformlogo", preset_id="p", title="The Matrix", log_tag="[T]")


def test_retry_job_keeps_it_while_there_is_still_no_art():
    _queue_42()
    _retry_job_with(_no_poster_result())
    row = _row("42")
    assert row and row["status"] == "pending" and row["reason"] == "no_poster" and row["retry_count"] == 1, row


def test_retry_job_resolves_it_once_art_exists():
    _queue_42()
    _retry_job_with({"rating_key": "42", "status": "ok", "needs_retry": False})
    row = _row("42")
    assert row is None or row["status"] == "resolved", row


def test_art_but_no_logo_switches_the_reason():
    _queue_42()
    _retry_job_with({"rating_key": "42", "status": "ok", "needs_retry": True, "retry_reason": "no_logo"})
    row = _row("42")
    assert row["status"] == "pending" and row["reason"] == "no_logo", row


if __name__ == "__main__":
    _harness.run([test_no_poster_result_asks_for_a_retry, test_queued_when_retry_is_on_and_not_when_off,
                  test_retry_job_keeps_it_while_there_is_still_no_art, test_retry_job_resolves_it_once_art_exists,
                  test_art_but_no_logo_switches_the_reason])
