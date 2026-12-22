"""v1.9.70: Simposter's own tags in Radarr/Sonarr for the titles it manages.
Only simposter* tags are added or removed; nothing is written unless the
instance has tagTitles on (sync after scan) or Sync tags now is used."""
import _harness
from backend import database as db, arr_client, arr_tags, poster_mode
from backend import mediux_follow as mf

RADARR = {"id": "r1", "type": "radarr", "name": "Radarr4k", "url": "http://radarr", "apiKey": "k", "tagTitles": True}
SONARR = {"id": "s1", "type": "sonarr", "name": "Sonarr4k", "url": "http://sonarr", "apiKey": "k", "tagTitles": True}
CALLS = []
STATE = {}
MODES = {}


def setup(movies=None, series=None, tags=None, instances=None):
    CALLS.clear(); MODES.clear()
    STATE.clear()
    STATE.update(tags=list(tags or [{"id": 1, "label": "aura"}]), movie=movies or [], series=series or [])
    ui = {"arrInstances": instances or [RADARR, SONARR],
          "libraryGroups": [
              {"id": "gm", "name": "Movies (4k)", "mediaType": "movie", "arrInstanceId": "r1",
               "members": [{"serverId": "plex-1", "libraryId": "1"}]},
              {"id": "gt", "name": "TV (4k)", "mediaType": "tv", "arrInstanceId": "s1",
               "members": [{"serverId": "plex-1", "libraryId": "2"}]}]}
    db.get_ui_settings = lambda: ui
    poster_mode.group_id_for = lambda s, l, m: "gm" if m == "movie" else "gt"

    def annotate(items, sid, lib, mt):
        for it in items:
            m = MODES.get(str(it["rating_key"]), "full")
            it["poster_mode"] = m if m != "follow" else "full"
            it["poster_following"] = {"creator": "x", "overlays": False} if m == "follow" else None
        return items
    poster_mode.annotate = annotate

    def get(url, key, path, timeout):
        CALLS.append(("GET", path))
        if path == "/api/v3/tag":
            return STATE["tags"]
        return STATE["movie" if path == "/api/v3/movie" else "series"]

    def send(method, url, key, path, body=None, timeout=30):
        CALLS.append((method, path, body))
        if path == "/api/v3/tag":
            new = {"id": len(STATE["tags"]) + 10, "label": body["label"]}
            STATE["tags"].append(new)
            return 201, new
        field = "movieIds" if "movie" in path else "seriesIds"
        for it in STATE["movie" if "movie" in path else "series"]:
            if it["id"] in body[field]:
                tags = set(it["tags"])
                (tags.update if body["applyTags"] == "add" else tags.difference_update)(body["tags"])
                it["tags"] = sorted(tags)
        return 202, {}
    arr_client._get = get
    arr_client._send = send
    arr_client.refresh = lambda iid, age=60: True


def movie(rk, tmdb):
    with db.get_db() as c:
        c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                  "VALUES (?, 'plex-1', '1', ?, 2020, ?)", (rk, f"M{rk}", tmdb))


def show(rk, tmdb, tvdb):
    with db.get_db() as c:
        c.execute("INSERT INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES (?, 'plex-1', '2', ?, 2020, ?, ?)", (rk, f"S{rk}", tmdb, tvdb))


def overlays(media_type, tmdb, season=-1):
    with db.get_db() as c:
        c.execute("INSERT INTO overlay_state (server_id, rating_key, season_index, media_type, tmdb_id, template_id, "
                  "options_json, summary_json, signature) VALUES ('plex-1', ?, ?, ?, ?, 'uniformlogo', '{}', '[]', 's')",
                  (f"o{tmdb}{season}", season, media_type, tmdb))


def labels(kind, item):
    by_id = {t["id"]: t["label"] for t in STATE["tags"]}
    return sorted(by_id[t] for t in item["tags"])


def test_radarr_tags_by_what_simposter_manages():
    setup(movies=[{"id": 11, "tmdbId": 100, "tags": [1]}, {"id": 12, "tmdbId": 200, "tags": []},
                  {"id": 13, "tmdbId": 300, "tags": []}, {"id": 14, "tmdbId": 400, "tags": []},
                  {"id": 15, "tmdbId": 500, "tags": []}])
    movie("a", 100); movie("b", 200); movie("c", 300); movie("d", 400); movie("e", 500)
    MODES.update(a="mediux_overlay", b="overlay_only", c="full", d="full", e="leave_alone")
    db.record_poster_history("c", "1", "Mc", 2020, "uniformlogo", "p", "sent_to_plex")   # design sent
    overlays("movie", 300)
    res = arr_tags.sync("r1")
    assert res["status"] == "ok", res
    m = {it["tmdbId"]: labels("radarr", it) for it in STATE["movie"]}
    assert m[100] == ["aura", "simposter", "simposter-overlay"], m      # other tag kept
    assert m[200] == ["simposter-overlay"], m                            # server poster + overlays
    assert m[300] == ["simposter", "simposter-overlay"], m               # design with overlays
    assert m[400] == [] and m[500] == [], m                              # never sent / keep server poster


def test_tags_come_off_when_no_longer_managed():
    setup(movies=[{"id": 11, "tmdbId": 100, "tags": []}])
    movie("a", 100)
    MODES.update(a="mediux")
    arr_tags.sync("r1")
    assert labels("radarr", STATE["movie"][0]) == ["simposter"]
    MODES.update(a="leave_alone")
    res = arr_tags.sync("r1")
    assert labels("radarr", STATE["movie"][0]) == [] and res["removed"] == {"simposter": 1}, res


def test_sonarr_series_season_titlecards_overlays():
    setup(series=[{"id": 21, "tvdbId": 9001, "tmdbId": 1399, "tags": []},
                  {"id": 22, "tvdbId": 9002, "tmdbId": 1400, "tags": []}])
    show("s1", 1399, 9001); show("s2", 1400, 9002)
    MODES.update(s1="follow", s2="full")
    mf.follow("gt", "tv", "tmdb:1399", "poster", 1, "9", "bob", "", False, "S")
    mf.follow("gt", "tv", "tmdb:1399", "title_card", 1001, "9", "bob", "", False, "S")
    overlays("tv", 1399, 1)
    res = arr_tags.sync("s1")
    assert res["status"] == "ok", res
    s = {it["tvdbId"]: labels("sonarr", it) for it in STATE["series"]}
    assert s[9001] == ["simposter-overlays", "simposter-season", "simposter-series", "simposter-titlecards"], s
    assert s[9002] == [], s


def test_remove_all_takes_only_ours_off():
    setup(movies=[{"id": 11, "tmdbId": 100, "tags": [1]}])
    movie("a", 100)
    MODES.update(a="mediux_overlay")
    arr_tags.sync("r1")
    res = arr_tags.sync("r1", remove_all=True)
    assert labels("radarr", STATE["movie"][0]) == ["aura"], res


def test_only_ours_hidden_from_rule_picker():
    assert arr_tags.is_ours("Simposter-Overlay") and not arr_tags.is_ours("aura")


def test_after_scan_only_for_ticked_instances():
    off = dict(RADARR, tagTitles=False)
    setup(movies=[{"id": 11, "tmdbId": 100, "tags": []}], instances=[off, dict(SONARR, tagTitles=False)])
    movie("a", 100)
    MODES.update(a="mediux")
    started = []
    real = arr_tags.sync
    arr_tags.sync = lambda iid, remove_all=False: started.append(iid)
    import time
    try:
        arr_tags.sync_after_scan()
        time.sleep(0.2)
        assert started == []
        setup(instances=[RADARR, dict(SONARR, tagTitles=False)])
        arr_tags.sync_after_scan()
        time.sleep(0.2)
        assert started == ["r1"], started
        started.clear()
        arr_tags.sync_after_scan("tv")       # a TV scan doesn't touch Radarr
        time.sleep(0.2)
        assert started == [], started
    finally:
        arr_tags.sync = real


def test_failure_reports_and_writes_nothing():
    setup(movies=[{"id": 11, "tmdbId": 100, "tags": []}])
    movie("a", 100)
    MODES.update(a="mediux")

    def bad(url, key, path, timeout):
        raise arr_client.ArrError("The API key was rejected")
    arr_client._get = bad
    res = arr_tags.sync("r1")
    assert res["status"] == "error" and "rejected" in res["error"], res
    assert not [c for c in CALLS if c[0] == "PUT"]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
