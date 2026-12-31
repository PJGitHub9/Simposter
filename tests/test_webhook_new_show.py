"""v2.1.23: a new show on a Jellyfin setup (All the Love Our Hearts Carry,
TVDB 451182) never got a poster. Sonarr's first import event looked for it
5 times 15 s apart by TVDB id only and gave up; every later episode event was
then skipped for 5 minutes as a duplicate. Now the lookup also uses the TMDb
and IMDb ids Sonarr sends, then the name and year, waits about 10 minutes in
growing steps, and a lookup that gives up clears the cooldown."""
import _harness

from backend.api import webhook_helpers, webhook_lookup, webhooks
from backend.media_server import jellyfin_client


class _Patch:
    def __init__(self):
        self._old = []

    def set(self, obj, name, value):
        self._old.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self._old):
            setattr(obj, name, value)


class _Resp:
    def __init__(self, items):
        self._items = items

    def raise_for_status(self):
        pass

    def json(self):
        return {"Items": self._items}


SHOWS = [
    {"Id": "new", "Name": "All the Love Our Hearts Carry", "ProductionYear": 2026,
     "ProviderIds": {"Tmdb": "283001", "Imdb": "tt3900001"}},
    {"Id": "old", "Name": "Another Show", "ProductionYear": 2019, "ProviderIds": {"Tvdb": "1"}},
]


def _client(p, items):
    c = jellyfin_client.JellyfinClient("jellyfin-1", "http://jf:8096", "k")
    p.set(jellyfin_client.requests, "get", lambda *a, **k: _Resp(items))
    return c


def test_show_without_tvdb_id_matches_by_tmdb_imdb_or_name():
    p = _Patch()
    try:
        c = _client(p, SHOWS)
        assert c.find_item_by_external_id(None, 451182, "tv", "lib") is None  # TVDB only: no match
        assert c.find_item_by_external_id(283001, 451182, "tv", "lib") == "new"
        assert c.find_item_by_external_id(None, 451182, "tv", "lib", imdb_id="TT3900001") == "new"
        assert c.find_item_by_external_id(None, 451182, "tv", "lib",
                                          title="All the Love Our Hearts Carry", year=2026) == "new"
    finally:
        p.undo()


def test_name_match_needs_one_fit_and_no_other_id():
    p = _Patch()
    twins = SHOWS + [{"Id": "dup", "Name": "All the Love Our Hearts Carry", "ProductionYear": 2026, "ProviderIds": {}}]
    try:
        c = _client(p, twins)
        assert c.find_item_by_external_id(None, 451182, "tv", "lib", title="All the Love Our Hearts Carry", year=2026) is None
        c = _client(p, [{"Id": "x", "Name": "All the Love Our Hearts Carry", "ProductionYear": 2026,
                         "ProviderIds": {"Tvdb": "999"}}])
        # Same name, but the server says it's another TVDB show.
        assert c.find_item_by_external_id(None, 451182, "tv", "lib", title="All the Love Our Hearts Carry", year=2026) is None
        c = _client(p, SHOWS)
        assert c.find_item_by_external_id(None, 451182, "tv", "lib", title="All the Love Our Hearts Carry", year=2020) is None
    finally:
        p.undo()


def test_retry_waits_grow_over_several_minutes():
    p = _Patch()
    slept = []
    calls = []
    try:
        p.set(webhook_lookup.time, "sleep", lambda s: slept.append(s))

        def find(_ext, _lib):
            calls.append(1)
            return ("id", "lib") if len(calls) == 6 else None
        r = webhook_lookup.find_plex_item_with_retry(find, 1, "tv", initial_delay=30,
                                                     delays=webhooks.MEDIA_SERVER_RETRY_DELAYS)
    finally:
        p.undo()
    assert r == ("id", "lib")
    assert slept == [30, 15, 15, 30, 30, 60], slept
    assert 9 * 60 <= 30 + sum(webhooks.MEDIA_SERVER_RETRY_DELAYS) <= 12 * 60


def test_failed_lookup_clears_the_cooldown():
    p = _Patch()
    cd = ("sonarr", "group-tv-1", "451182:1", "tv")
    try:
        assert webhook_helpers._check_scoped_cooldown(*cd) == ""
        assert webhook_helpers._check_scoped_cooldown(*cd) == "self"  # a second event is a duplicate
        p.set(webhooks, "find_plex_item_with_retry", lambda **k: None)
        webhooks.process_media_server_webhook_with_retry(
            server_id=None, media_type="tv", tmdb_id=None, tvdb_id=451182, title="All the Love Our Hearts Carry",
            year=2026, template_id="", preset_id="", auto_send=True, library_id=None,
            candidates=[("jellyfin-1", "lib")], initial_delay=0, cooldown=cd)
        assert webhook_helpers._check_scoped_cooldown(*cd) == ""  # the next event runs
    finally:
        p.undo()


def test_sonarr_ids_reach_the_lookup():
    p = _Patch()
    seen = {}
    try:
        def fake_find(sid, tmdb, tvdb, media_type, lid, **hints):
            seen.update(tmdb=tmdb, tvdb=tvdb, **hints)
            return None
        p.set(webhook_lookup, "find_media_server_item_by_external_id", fake_find)
        webhook_lookup._find_on_candidates([("jellyfin-1", "lib")], 283001, 451182, "tv",
                                           imdb_id="tt3900001", title="All the Love Our Hearts Carry", year=2026)
    finally:
        p.undo()
    assert seen == {"tmdb": 283001, "tvdb": 451182, "imdb_id": "tt3900001",
                    "title": "All the Love Our Hearts Carry", "year": 2026}, seen


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
