"""v1.9.16/v1.9.17: the Boxsets page lists every boxset the library's titles are in,
from a scan (each MediUX set's detail names its boxset). Set and title answers
are kept, so a second scan reads nothing new; MediUX failing stops the scan."""
import time
import _harness
from backend import database as db, mediux_client, mediux_boxset as mb
from backend.api import mediux_follow as api

CALLS = []
FAIL = {"on": False}
# Fake MediUX: movie 1 has movie sets 10 (boxset 500) and 11 (none) and is in
# collection 900 (sets 20 -> boxset 501, 21 -> boxset 500). Movie 2 is in the
# same collection with no movie sets. Movie 3 isn't on MediUX. Show 7: set 30 -> 502.
DATA = {
    "/movies/1/sets": [{"id": 10}, {"id": 11}], "/movies/1": {"collection": {"id": 900}},
    "/movies/2/sets": [], "/movies/2": {"collection": {"id": 900}},
    "/collections/900/sets": [{"id": 20}, {"id": 21}],
    "/movie-set/10": {"group": {"kind": "boxset", "id": 500}}, "/movie-set/11": {"group": None},
    "/collection-set/20": {"group": {"kind": "boxset", "id": 501}},
    "/collection-set/21": {"group": {"kind": "boxset", "id": 500}},
    "/movies/4/sets": [{"id": 40}], "/movies/4": {},
    "/movie-set/40": {"group": {"kind": "boxset", "id": 500}},
    "/shows/7/sets": [{"id": 30}], "/show-set/30": {"group": {"kind": "boxset", "id": 502}},
}


def _json(path):
    if FAIL["on"]:
        raise mediux_client._Failed("MediUX rate limit")
    CALLS.append(path)
    if path.startswith("/boxsets/"):
        bid = int(path.rsplit("/", 1)[1])
        sets = [{"kind": "movieSet", "id": 40, "movie": {"id": 4, "title": "Four"}}] if bid == 500 else []
        return {"id": bid, "title": f"Box {bid}", "creator": {"username": "c%d" % bid}, "sets": sets}
    return DATA.get(path)


def _lookup(fam, tid):
    if FAIL["on"]:
        raise mediux_client._Failed("MediUX rate limit")
    CALLS.append(f"lookup {fam} {tid}")
    return None if tid == 3 else tid


mediux_client._json = _json
mediux_client._lookup = _lookup
mediux_client.is_enabled = lambda: True


def _setup(extra=()):
    CALLS.clear(); FAIL["on"] = False
    mb._SCAN_WORKERS = 6; mb._RATE_LIMIT_PAUSE = 0
    mb._cache.clear()
    with db.get_db() as c:
        for rk, tmdb, t in (("a", 1, "One"), ("b", 2, "Two"), ("c", 3, "Three")) + tuple(extra):
            c.execute("INSERT INTO movie_cache (rating_key, server_id, library_id, title, year, tmdb_id) "
                      "VALUES (?,?,?,?,?,?)", (rk, "plex-1", "lib-1", t, 2000, tmdb))
        c.commit()


def _scan(force=False):
    assert mb.start_scan("plex-1", "lib-1", "movie", force)
    for _ in range(200):
        if not mb.scan_status()["running"]:
            return mb.scan_status()
        time.sleep(0.02)
    raise AssertionError("scan didn't finish")


def test_scan_finds_movie_and_collection_boxsets():
    _setup()
    st = _scan()
    assert st["error"] == "" and st["done"] == 3 and st["found"] == 2, st
    # The collection's sets are read once for both movies.
    assert CALLS.count("/collections/900/sets") == 1 and CALLS.count("/collection-set/20") == 1
    got = mb.available("plex-1", "lib-1", "movie")
    assert got["scanned"] == 3 and got["library_total"] == 3
    by = {b["id"]: b for b in got["boxsets"]}
    assert set(by) == {"500", "501"}
    assert by["500"]["titles"] == ["One", "Two"] and by["500"]["in_library"] == 2
    assert by["501"]["in_library"] == 2 and by["500"]["title"] == "Box 500" and by["500"]["creator"] == "c500"
    assert got["boxsets"][0]["in_library"] >= got["boxsets"][-1]["in_library"]
    assert not by["500"]["applied"]


def test_second_scan_reads_nothing_new_and_force_rereads_titles():
    _setup()
    _scan()
    CALLS.clear()
    st = _scan()
    assert st["skipped"] == 3 and st["found"] == 2 and CALLS == [], CALLS
    st = _scan(force=True)
    # Titles are read again, but set answers are still fresh in the database.
    assert "lookup movies 1" in CALLS and not any(c.startswith("/movie-set/") for c in CALLS), CALLS


def test_failures_stop_the_scan_and_keep_what_was_read():
    _setup()
    FAIL["on"] = True
    st = _scan()
    assert not st["running"] and "MediUX stopped answering" in st["error"] and st["done"] == 3, st
    assert mb.available("plex-1", "lib-1", "movie")["scanned"] == 0


def test_applied_flag_and_show_scan():
    _setup()
    _scan()
    from backend import custom_posters
    gid, _ = custom_posters.group_members("plex-1", "lib-1", "movie")
    mb.remember(gid, "movie", {"id": "500", "title": "Box 500", "creator": "c500", "set_ids": []}, ["poster"], False)
    by = {b["id"]: b for b in mb.available("plex-1", "lib-1", "movie")["boxsets"]}
    assert by["500"]["applied"] and not by["501"]["applied"]
    assert mb.scan_title("tv", 7) == ["502"]


def test_found_boxset_answers_for_its_other_sets():
    # Reading boxset 500 (found on movie 1) tells which boxset set 40 is in,
    # so movie 4's set needs no request of its own.
    _setup(extra=(("d", 4, "Four"),))
    mb._SCAN_WORKERS = 1
    st = _scan()
    assert st["found"] == 2 and "/movie-set/40" not in CALLS, CALLS
    by = {b["id"]: b for b in mb.available("plex-1", "lib-1", "movie")["boxsets"]}
    assert by["500"]["titles"] == ["Four", "One", "Two"]


def test_rate_limit_waits_and_retries_the_title():
    _setup()
    orig = mediux_client._lookup
    hits = {"n": 0}

    def flaky(fam, tid):
        if tid == 1 and hits["n"] == 0:
            hits["n"] += 1
            raise mediux_client._Failed("MediUX rate limit")
        return orig(fam, tid)
    mediux_client._lookup = flaky
    try:
        st = _scan()
    finally:
        mediux_client._lookup = orig
    assert st["error"] == "" and st["found"] == 2 and hits["n"] == 1, st


def test_routes_not_taken_by_boxset_id():
    paths = [r.path for r in api.router.routes]
    i = paths.index("/mediux-boxsets/{boxset_id}")
    assert paths.index("/mediux-boxsets/available") < i and paths.index("/mediux-boxsets/scan") < i


if __name__ == "__main__":
    _harness.run([test_scan_finds_movie_and_collection_boxsets, test_second_scan_reads_nothing_new_and_force_rereads_titles,
                  test_failures_stop_the_scan_and_keep_what_was_read, test_applied_flag_and_show_scan,
                  test_found_boxset_answers_for_its_other_sets, test_rate_limit_waits_and_retries_the_title,
                  test_routes_not_taken_by_boxset_id])
