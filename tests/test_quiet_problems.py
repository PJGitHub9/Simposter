"""v2.2.0-beta.15: quieter MediUX imports and Logs page Problems.

- A poster the overlay preset draws nothing on (often season posters) goes out
  as the set made it, instead of being skipped and counted as an error on
  every server ("preset has no overlays").
- Per-show import problems are logged reason first, so the Problems list
  groups them; old-style lines and server ids group too.
- TMDb's 404 for a season it doesn't have is INFO, not a warning.
"""
import logging
import tempfile
from pathlib import Path

import _harness
from backend import custom_posters, poster_mode, overlay_only, log_problems, tmdb_client
from backend import mediux_follow as mf
import backend.mediux_first as mediux_first

sent = []


def _setup():
    sent.clear()
    custom_posters.download = lambda url, force=False: b"img:" + url.encode()
    custom_posters.store = lambda *a, **k: None
    custom_posters._season_keys = lambda c: {1: f"{c['rating_key']}-s1", 2: f"{c['rating_key']}-s2"}
    custom_posters._upload_as_is = lambda c, is_tv, si, data, title, year, is_collection=False, source="x": \
        sent.append((c["server_id"], c["rating_key"], si))
    poster_mode.set_manual = lambda *a, **k: 1
    mediux_first.library_overlay = lambda *a, **k: {"template_id": "uniformlogo", "preset_id": "p"}
    mf.follow = lambda *a, **k: None


COPIES = [{"server_id": "plex-1", "rating_key": "10", "library_id": "a"},
          {"server_id": "jellyfin-ab12", "rating_key": "j10", "library_id": "b"}]
ENTRIES = {-1: {"url": "https://img/p.png", "image_id": "p"},
           1: {"url": "https://img/s1.png", "image_id": "s1"},
           2: {"url": "https://img/s2.png", "image_id": "s2"}}


def _fake_title(results):
    overlay_only.apply_for_title = lambda *a, **k: {"status": "ok", "results": results}


def test_bare_seasons_sent_as_is_not_errors():
    _setup()
    res = []
    for c in COPIES:
        res.append({"status": "ok", "server_id": c["server_id"], "season_index": None,
                    "copy_rating_key": c["rating_key"]})
        for n in (1, 2):
            res.append({"status": "skipped", "reason": overlay_only.NO_OVERLAYS, "server_id": c["server_id"],
                        "season_index": n, "copy_rating_key": c["rating_key"]})
    _fake_title(res)
    out_sent, errors = [], []
    mf._import_posters("g", "tv", 1, None, "tmdb:1", COPIES, ENTRIES, "9", "bob", True, "Bait", 2024,
                       out_sent, errors)
    assert errors == [], errors
    assert out_sent == ["poster"]
    assert sorted(sent) == sorted([("plex-1", "10-s1", 1), ("plex-1", "10-s2", 2),
                                   ("jellyfin-ab12", "j10-s1", 1), ("jellyfin-ab12", "j10-s2", 2)]), sent


def test_whole_preset_empty_still_sends_poster():
    _setup()
    _fake_title([{"status": "skipped", "reason": overlay_only.NO_OVERLAYS, "server_id": "plex-1",
                  "season_index": None, "copy_rating_key": "10"}])
    out_sent, errors = [], []
    mf._import_posters("g", "movie", 1, None, "tmdb:1", COPIES[:1], {-1: ENTRIES[-1]}, "9", "bob", True,
                       "Film", 2024, out_sent, errors)
    assert errors == [] and out_sent == ["poster"] and sent == [("plex-1", "10", None)], (errors, sent)


def test_other_skip_reasons_stay_errors():
    _setup()
    _fake_title([{"status": "skipped", "reason": "no clean copy", "server_id": "plex-1",
                  "season_index": None, "copy_rating_key": "10"}])
    out_sent, errors = [], []
    mf._import_posters("g", "movie", 1, None, "tmdb:1", COPIES[:1], {-1: ENTRIES[-1]}, "9", "bob", True,
                       "Film", 2024, out_sent, errors)
    assert errors == ["poster on plex-1: no clean copy"] and out_sent == [] and sent == [], (errors, sent)


def test_bare_upload_failure_is_an_error():
    _setup()
    def boom(*a, **k):
        raise RuntimeError("Plex said no")
    custom_posters._upload_as_is = boom
    _fake_title([{"status": "skipped", "reason": overlay_only.NO_OVERLAYS, "server_id": "plex-1",
                  "season_index": None, "copy_rating_key": "10"}])
    out_sent, errors = [], []
    mf._import_posters("g", "movie", 1, None, "tmdb:1", COPIES[:1], {-1: ENTRIES[-1]}, "9", "bob", True,
                       "Film", 2024, out_sent, errors)
    assert out_sent == [] and errors == ["poster on plex-1: Plex said no"], errors


LOG = """\
2026-12-28 10:19:00,1 [WARNING] [MEDIUX_FOLLOW]   Yellowstone (2018): poster on plex-1: preset has no overlays
2026-12-28 10:19:01,1 [WARNING] [MEDIUX_FOLLOW]   Bait: poster on silo-a1c2b3c4: preset has no overlays
2026-12-28 10:19:02,1 [WARNING] [MEDIUX_FOLLOW]   Bait: logo: timed out
2026-12-28 10:19:03,1 [WARNING] [MEDIUX_FOLLOW] Import problem: season 2 on plex-1: timed out (for Bait)
2026-12-28 10:19:04,1 [WARNING] [MEDIUX_FOLLOW] Import problem: season 3 on jellyfin-ab12: timed out (for The Lord of the Rings: The Rings of Power)
2026-12-28 10:19:05,1 [ERROR] [PREVIEW] No background URL available after all lookups (rating_key=1 [Count My Lies (2026)], is_tv=True)
2026-12-28 10:19:06,1 [ERROR] [PREVIEW] No background URL available after all lookups (rating_key=2 [Bait], is_tv=True)
2026-12-28 10:19:07,1 [WARNING] [SILO_CLIENT:silo-a1c2b3c4] Silo keeps one poster
2026-12-28 10:19:08,1 [WARNING] [SILO_CLIENT:silo-b9z8] Silo keeps one poster
"""


def test_problems_group_per_show_lines():
    p = Path(tempfile.mkdtemp()) / "x.log"
    p.write_text(LOG)
    counts = {g["key"]: g["count"] for g in log_problems.summarize(p)["groups"]}
    assert counts == {"mediux_no_overlays": 2, "mediux_old": 1, "mediux:season # on <server>: timed out": 2,
                      "preview_no_background": 2, "other:[SILO_CLIENT:<server>] Silo keeps one poster": 2}, counts


def test_import_problem_line_format_matches_grouping():
    # The line import_set writes must be the one log_problems groups by reason.
    import inspect
    src = inspect.getsource(mf.import_set)
    assert '"[MEDIUX_FOLLOW] Import problem: %s (for %s)"' in src
    assert log_problems._MEDIUX.match("[MEDIUX_FOLLOW] Import problem: poster on plex-1: x (for A: B (2020))")


class _Resp:
    def __init__(self, code):
        self.status_code = code
        self.text = "{}"

    def raise_for_status(self):
        import requests
        raise requests.HTTPError(f"{self.status_code} Client Error", response=self)


def _tmdb_levels(path, code):
    tmdb_client.settings.TMDB_API_KEY = "k"
    tmdb_client._apply_rate_limit = lambda: None
    tmdb_client._session.get = lambda *a, **k: _Resp(code)
    seen = []

    class H(logging.Handler):
        def emit(self, rec):
            seen.append(rec.levelno)
    h = H()
    tmdb_client.logger.addHandler(h)
    try:
        tmdb_client._tmdb_get(path, {})
    except tmdb_client.TMDBError as e:
        assert e.status_code == code
    finally:
        tmdb_client.logger.removeHandler(h)
    return seen


def test_tmdb_missing_season_is_info():
    assert logging.WARNING not in _tmdb_levels("/tv/1/season/9", 404)
    assert logging.WARNING in _tmdb_levels("/tv/1", 404)
    assert logging.WARNING in _tmdb_levels("/tv/1/season/9", 401)


if __name__ == "__main__":
    _harness.run([test_bare_seasons_sent_as_is_not_errors, test_whole_preset_empty_still_sends_poster,
                  test_other_skip_reasons_stay_errors, test_bare_upload_failure_is_an_error,
                  test_problems_group_per_show_lines, test_import_problem_line_format_matches_grouping,
                  test_tmdb_missing_season_is_info])
