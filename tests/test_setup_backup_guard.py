"""v1.9.165: the setup's existing-titles run only changes titles the artwork
backup saved: a failed download isn't "no poster", and a backup that never
started or stopped blocks the run."""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import mock

import requests

import _harness
from backend import database as db
from backend import first_run, full_copy
from backend.media_server import ImageType
from test_full_copy import FakeClient, MOVIES, _patches, _wait_idle

ROWS = [{**m, "tmdb_id": t} for m, t in zip(
    [MOVIES[0], {"rating_key": "mv3", "title": "Ronin", "year": 1998, "server_id": "jf-1"}], (949, 8195))]


class Flaky(FakeClient):
    """Posters in `down` can't be read, those in `none` have none."""
    def __init__(self, down=(), none=(), what=ImageType.POSTER):
        super().__init__()
        self.down, self.none, self.what = set(down), set(none), what

    def read_image(self, key, image_type):
        if image_type == self.what:
            if key in self.down:
                raise RuntimeError("the server answered 500")
            if key in self.none:
                return None
        return self.download_image(key, image_type)


def _copy(client):
    with ExitStack() as st:
        for p in _patches(client):
            st.enter_context(p)
        st.enter_context(mock.patch.object(db, "get_cached_movies", side_effect=lambda library_id=None: ROWS if library_id == "m1" else []))
        out = full_copy.start(title_cards=True)
        _wait_idle()
    return out["copy_id"]


def _run(backup):
    """The groups' state after the run, and the keys it would have changed."""
    batches = []
    group = {"id": "g-movies", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "jf-1", "libraryId": "m1"}]}
    with ExitStack() as st:
        st.enter_context(mock.patch.object(first_run, "_find_group", return_value=group))
        st.enter_context(mock.patch.object(first_run, "_titles", return_value=[dict(r) for r in ROWS]))
        st.enter_context(mock.patch.object(first_run, "_template_of", return_value="uniformlogo"))
        st.enter_context(mock.patch.object(first_run, "_wait_idle", return_value=True))
        st.enter_context(mock.patch.object(first_run, "_build_request",
                                           side_effect=lambda g, p, t, keys: (SimpleNamespace(keys=keys), False)))
        st.enter_context(mock.patch("backend.api.batch._execute_batch", side_effect=lambda req, tv: batches.append(req.keys)))
        first_run._status["groups"] = [{"state": "queued", "error": None, "not_backed_up": 0}]
        first_run._run([{"group_id": "g-movies", "mode": "full", "preset_id": "p"}], backup)
    return first_run.get_status()["groups"][0], batches


def test_title_that_failed_to_download_is_left_alone():
    cid = _copy(Flaky(down=["mv1"]))
    lib = next(l for l in full_copy.get_copy(cid)["libraries"] if l["key"] == "jf-1|m1")
    assert lib["failed"] == 1 and lib["no_poster"] == 0, lib
    g, batches = _run({"copy_id": cid})
    assert batches == [["mv3"]] and g["state"] == "done" and g["not_backed_up"] == 1, (g, batches)


def test_nothing_changes_when_every_download_failed():
    g, batches = _run({"copy_id": _copy(Flaky(down=["mv1", "mv3"]))})
    assert batches == [] and g["state"] == "skipped" and "couldn't save" in g["error"], g


def test_title_with_no_poster_is_still_processed():
    cid = _copy(Flaky(none=["mv1"]))
    lib = next(l for l in full_copy.get_copy(cid)["libraries"] if l["key"] == "jf-1|m1")
    assert lib["failed"] == 0 and lib["no_poster"] == 1, lib
    g, batches = _run({"copy_id": cid})
    assert batches == [["mv1", "mv3"]] and g["not_backed_up"] == 0, (g, batches)


def test_failed_backdrop_is_reported_but_doesnt_hold_the_poster():
    cid = _copy(Flaky(down=["mv1"], what=ImageType.BACKDROP))
    assert full_copy.get_copy(cid)["failed"] == 1
    assert _run({"copy_id": cid})[1] == [["mv1", "mv3"]]


def test_backup_that_never_started_blocks_the_run():
    _copy(FakeClient())  # an older good copy must not count
    g, batches = _run({"copy_id": None, "error": "A backup or restore is already running."})
    assert batches == [] and g["state"] == "skipped", g
    assert "didn't start (A backup or restore is already running)" in g["error"], g


def test_backup_that_stopped_or_missed_a_library_blocks_the_run():
    cid = _copy(FakeClient())
    p = full_copy.copy_dir(cid) / "copy.json"
    info = full_copy._read_json(p)
    info["libraries"] = [r for r in info["libraries"] if r["key"] != "jf-1|m1"]
    full_copy._write_json(p, info)
    for copy_id in (cid, "gone", "../x"):
        g, batches = _run({"copy_id": copy_id})
        assert batches == [] and "didn't finish" in g["error"], (copy_id, g)


def test_no_backup_asked_for_runs_as_before():
    full_copy._status.update(state="idle", libraries={})
    assert _run(None)[1] == [["mv1", "mv3"]]


def test_api_passes_the_backup_on():
    from backend.api import first_run as api
    choice = {"group_id": "g", "mode": "full"}
    with mock.patch.object(first_run, "start", return_value=True) as start:
        api.api_first_run_start(api.FirstRunStart(choices=[choice], backup_required=True, backup_error="x"))
        assert start.call_args[0][1] == {"copy_id": None, "error": "x"}
        api.api_first_run_start(api.FirstRunStart(choices=[choice]))
        assert start.call_args[0][1] is None


def _resp(status, content=b""):
    r = requests.Response()
    r.status_code, r._content = status, content
    return r


def test_clients_tell_missing_from_failed():
    from backend.media_server import jellyfin_client, plex_client
    jf = jellyfin_client.JellyfinClient.__new__(jellyfin_client.JellyfinClient)
    jf.url, jf.server_id, jf._headers = "http://jf.test", "jf-1", lambda: {}
    px = plex_client.PlexClient.__new__(plex_client.PlexClient)
    px.server_id = "plex-1"
    for client, target in ((jf, jellyfin_client.requests), (px, plex_client.plex_session)):
        def read(answer):
            with mock.patch.object(target, "get", side_effect=answer if isinstance(answer, Exception) else None, return_value=answer):
                return client.read_image("1", ImageType.POSTER)
        assert read(_resp(200, b"img")) == b"img"
        assert read(_resp(404)) is None
        for bad in (_resp(500), _resp(401), requests.ConnectionError("down")):
            try:
                read(bad)
            except Exception:
                continue
            raise AssertionError(f"{client} took {bad} for a missing poster")


def test_plex_logo_and_silo_still_that_failed():
    """Neither has a plain image address, so both are looked up first."""
    from backend.media_server import plex_client, silo_client
    px = plex_client.PlexClient.__new__(plex_client.PlexClient)
    px.server_id = "plex-1"
    listed = _resp(200, b'{"MediaContainer": {"Metadata": [{"Image": [{"type": "clearLogo", "url": "/logo"}]}]}}')
    empty = _resp(200, b'{"MediaContainer": {"Metadata": [{}]}}')
    for answers, want in (([listed, _resp(200, b"img")], b"img"), ([empty], None), ([listed, _resp(500)], "raises"), ([_resp(503)], "raises")):
        with mock.patch.object(plex_client.plex_session, "get", side_effect=answers):
            try:
                got = px.read_image("1", ImageType.LOGO)
            except RuntimeError:
                got = "raises"
        assert got == want, (answers, got)
        with mock.patch.object(plex_client.plex_session, "get", side_effect=answers):
            assert px.download_image("1", ImageType.LOGO) == (None if want == "raises" else want)

    si = silo_client.SiloClient.__new__(silo_client.SiloClient)
    si.url, si.server_id = "http://silo.test", "s"
    silo_client._episode_home[(si.url, "ep1")] = ("series", 1)
    si._get = mock.Mock(side_effect=RuntimeError("down"))
    assert si.download_episode_still("ep1") is None
    try:
        si.download_episode_still("ep1", strict=True)
    except RuntimeError:
        return
    raise AssertionError("a failed read was taken for no card")


def test_show_whose_seasons_cant_be_listed_is_held():
    class NoSeasons(FakeClient):
        def list_seasons(self, key):
            raise RuntimeError("down")
    cid = _copy(NoSeasons())
    assert [f["rating_key"] for f in full_copy.failed_titles(cid, [("jf-1", "t1")])] == ["sh1"]


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
