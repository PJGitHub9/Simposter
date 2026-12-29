"""v1.9.160: a full copy of every library's artwork (setup wizard's backup),
kept once and never overwritten, restored per title / library / all, and the
setup's existing-titles run waits for it."""
import io
import shutil
import time
from unittest import mock

import _harness
from backend import database as db
from backend import full_copy, first_run
from backend.media_server import ImageType

PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 20
JPG = b"\xff\xd8\xff" + b"j" * 20


class FakeClient:
    def __init__(self):
        self.uploads = []

    def download_image(self, key, image_type):
        if image_type == ImageType.POSTER:
            return JPG + key.encode()
        if image_type == ImageType.LOGO:
            return PNG
        if image_type == ImageType.BACKDROP:
            return JPG
        return None

    def upload_image(self, key, image_type, data, ctype, is_collection=False):
        if key == "gone":
            raise RuntimeError("404")
        self.uploads.append((key, image_type, data[:4]))

    def list_seasons(self, key):
        return [{"key": f"{key}-s1", "index": 1}, {"key": f"{key}-s2", "index": 2}]

    def list_episodes(self, key):
        return [{"key": f"{key}-e1", "season": 1, "episode": 1, "title": "Pilot"},
                {"key": f"{key}-e2", "season": 1, "episode": 2, "title": "Two"}]


UI = {"libraryGroups": [
    {"id": "g-movies", "mediaType": "movie", "members": [{"serverId": "jf-1", "libraryId": "m1"}]},
    {"id": "g-tv", "mediaType": "tv", "members": [{"serverId": "jf-1", "libraryId": "t1"}]},
]}
MOVIES = [{"rating_key": "mv1", "title": "Heat", "year": 1995, "server_id": "jf-1"},
          {"rating_key": "mv2", "title": "Heat", "year": 1995, "server_id": "jf-1"},
          {"rating_key": "other", "title": "Other server", "year": 2000, "server_id": "plex-1"}]
SHOWS = [{"rating_key": "sh1", "title": "Severance", "year": 2022, "server_id": "jf-1",
          "seasons": [{"index": 1}, {"index": 2}]}]


def _patches(client):
    return [
        mock.patch.object(db, "get_ui_settings", return_value=UI),
        mock.patch.object(db, "get_cached_movies", side_effect=lambda library_id=None: MOVIES if library_id == "m1" else []),
        mock.patch.object(db, "get_cached_tv_shows", side_effect=lambda library_id=None: SHOWS if library_id == "t1" else []),
        mock.patch("backend.media_server.get_client", return_value=client),
        mock.patch("backend.mediux_follow._server_type", return_value="jellyfin"),
        mock.patch("backend.media_server.get_server_label", return_value="Jellyfin"),
        mock.patch("backend.save_paths.resolve_library_label", side_effect=lambda lid, keep_raw_id=False: {"m1": "Movies", "t1": "TV"}[lid]),
        mock.patch("backend.title_cards._client", return_value=client),
    ]


def _wait_idle():
    from backend.api.backup import backup_status
    for _ in range(200):
        if backup_status["state"] != "running":
            return
        time.sleep(0.05)
    raise AssertionError("still running")


def _make_copy(client, title_cards=True):
    from contextlib import ExitStack
    with ExitStack() as st:
        for p in _patches(client):
            st.enter_context(p)
        out = full_copy.start(title_cards=title_cards)
        _wait_idle()
    return out["copy_id"]


def test_copy_saves_every_kind_once_and_never_overwrites():
    client = FakeClient()
    copy_id = _make_copy(client)
    info = full_copy.get_copy(copy_id)
    assert info["state"] == "done", info
    libs = {l["key"]: l for l in info["libraries"]}
    movies, tv = libs["jf-1|m1"], libs["jf-1|t1"]
    # Two movies named the same: both kept, the second with its id added.
    # Each: poster, logo, backdrop (thumb art has none on the fake server).
    assert movies["titles"] == 2 and movies["files"] == 6, movies
    # Show: poster, logo, backdrop, 2 season posters, 2 title cards.
    assert tv["files"] == 7, tv
    d = full_copy.copy_dir(copy_id)
    names = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())
    assert "Movies (Jellyfin)/posters/Heat (1995).jpg" in names, names
    assert "Movies (Jellyfin)/posters/Heat (1995) [mv2].jpg" in names, names
    assert "Movies (Jellyfin)/logos/Heat (1995).png" in names, names
    assert "TV (Jellyfin)/seasons/Severance (2022) - Season 02.jpg" in names, names
    assert "TV (Jellyfin)/title_cards/Severance (2022)/S01E02.jpg" in names, names
    # A second copy is a new folder; the first stays as it was.
    second = _make_copy(client, title_cards=False)
    assert second != copy_id
    assert full_copy.get_copy(copy_id)["files"] == 13
    assert full_copy.status()["state"] == "done"


def test_restore_one_title_puts_back_its_files_on_the_same_items():
    client = FakeClient()
    copy_id = _make_copy(client)
    titles = full_copy.titles(copy_id, "jf-1|t1")
    assert [t["key"] for t in titles] == ["sh1"] and titles[0]["art"]["title_card"] == 2, titles
    from contextlib import ExitStack
    with ExitStack() as st:
        for p in _patches(client):
            st.enter_context(p)
        n = full_copy.restore(copy_id, ["jf-1|t1"], ["poster", "season", "title_card"], ["sh1"])
        _wait_idle()
    assert n == 5, n
    keys = sorted(k for k, _t, _d in client.uploads)
    assert keys == ["sh1", "sh1-e1", "sh1-e2", "sh1-s1", "sh1-s2"], keys


def test_restore_falls_back_to_the_new_id_by_title_and_year():
    e = {"asset_type": "poster", "library_id": "m1", "server_id": "jf-1", "title": "Severance", "year": 2022}
    with mock.patch.object(db, "get_cached_tv_shows", return_value=[{"rating_key": "new", "title": "Severance", "year": 2022, "server_id": "jf-1"}]), \
         mock.patch.object(db, "get_cached_movies", return_value=[]):
        assert full_copy._new_key(e) == "new"
        assert full_copy._new_key({**e, "asset_type": "season"}) is None


def test_existing_titles_run_waits_for_the_backup_and_skips_if_it_failed():
    pairs = [("jf-1", "m1")]
    with full_copy._lock:
        full_copy._status.update(state="running", libraries={"jf-1|m1": {"state": "running"}})
    assert full_copy.pending(pairs)
    assert not full_copy.wait_for(pairs, timeout=0.1, poll=0.02)
    with full_copy._lock:
        full_copy._status.update(state="error", libraries={"jf-1|m1": {"state": "running"}})
    assert not full_copy.pending(pairs)
    assert full_copy.covered(pairs) is False
    assert full_copy.covered([("plex-1", "9")]) is None
    with full_copy._lock:
        full_copy._status.update(state="done", libraries={"jf-1|m1": {"state": "done"}})
    assert full_copy.covered(pairs) is True
    assert "full_copy.pending(pairs)" in open(first_run.__file__).read()


def test_bad_copy_ids_are_refused():
    for bad in ("..", "a/b", "", "x;y"):
        try:
            full_copy.copy_dir(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_estimate_counts_titles_seasons_and_cards():
    from contextlib import ExitStack
    shutil.rmtree(full_copy.root(), ignore_errors=True)  # the other tests' copies
    with ExitStack() as st:
        for p in _patches(FakeClient()):
            st.enter_context(p)
        with_cards = full_copy.estimate(True)
        without = full_copy.estimate(False)
    tv = next(l for l in with_cards["libraries"] if l["library_id"] == "t1")
    assert tv["titles"] == 1 and tv["seasons"] == 2, tv
    assert with_cards["mb"] > without["mb"]


def test_estimate_uses_the_sizes_of_the_last_copy():
    from contextlib import ExitStack
    shutil.rmtree(full_copy.root(), ignore_errors=True)  # the other tests' copies
    mb = 1048576
    # The library now: 10 shows of 3 seasons; the copy had one show of 1 season.
    shows = [{"rating_key": f"n{i}", "title": f"Show {i}", "year": 2020, "server_id": "jf-1",
              "seasons": [{"index": 1}, {"index": 2}, {"index": 3}]} for i in range(10)]
    with ExitStack() as st:
        for p in _patches(FakeClient()):
            st.enter_context(p)
        st.enter_context(mock.patch.object(
            db, "get_cached_tv_shows", side_effect=lambda library_id=None: shows if library_id == "t1" else []))

        def copy(copy_id, poster, season, cards):
            base = full_copy.copy_dir(copy_id)
            (base / "TV").mkdir(parents=True)
            files = {"p.png": {"asset_type": "poster", "rating_key": "a", "size": (poster - 1) * mb},
                     "l.png": {"asset_type": "logo", "rating_key": "a", "size": mb},
                     "s.png": {"asset_type": "season", "rating_key": "a1", "show_key": "a", "season_index": 1,
                               "size": season * mb}}
            for n in range(cards):
                files[f"c{n}.jpg"] = {"asset_type": "title_card", "rating_key": f"e{n}", "show_key": "a",
                                      "season_index": 1, "episode": n, "size": mb}
            full_copy._write_json(base / "TV" / "manifest.json", {"files": files})
            full_copy._write_json(base / "copy.json", {
                "id": copy_id, "state": "done", "title_cards": bool(cards),
                "libraries": [{"key": "jf-1|t1", "folder": "TV", "titles": 1, "state": "done"}]})

        def tv(with_cards):
            return next(l for l in full_copy.estimate(with_cards)["libraries"] if l["library_id"] == "t1")["mb"]

        copy("2099-01-01_000000", 4, 2, 5)
        assert (tv(False), tv(True)) == (10 * 4 + 30 * 2, 10 * 4 + 30 * 2 + 30 * 5)
        copy("2099-01-02_000000", 6, 3, 0)            # newer, without title cards: their size stays known
        assert (tv(False), tv(True)) == (10 * 6 + 30 * 3, 10 * 6 + 30 * 3 + 30 * 5)
        movies = next(l for l in full_copy.estimate()["libraries"] if l["library_id"] == "m1")
        assert movies["mb"] == 4, movies               # never backed up: the rough sizes


if __name__ == "__main__":
    _harness.run([
        test_copy_saves_every_kind_once_and_never_overwrites,
        test_restore_one_title_puts_back_its_files_on_the_same_items,
        test_restore_falls_back_to_the_new_id_by_title_and_year,
        test_existing_titles_run_waits_for_the_backup_and_skips_if_it_failed,
        test_bad_copy_ids_are_refused,
        test_estimate_counts_titles_seasons_and_cards,
        test_estimate_uses_the_sizes_of_the_last_copy,
    ])
