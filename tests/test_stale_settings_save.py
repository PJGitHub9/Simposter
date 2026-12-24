"""Review H4: a Settings save from a store loaded earlier must not put back an
older preferred server or older manual collection matches, which their own
endpoints save. Removing a media server still clears its entries."""
import json
import _harness
from _harness import db
from backend.api import ui_settings as uis
from backend.schemas import UISettings

SERVERS = [{"id": "plex-1", "type": "plex", "name": "Plex", "url": "http://p", "enabled": True},
           {"id": "jf-1", "type": "jellyfin", "name": "JF", "url": "http://j", "enabled": True}]


def group(pref=None, overrides=None):
    return {"id": "g1", "name": "Movies", "mediaType": "movie",
            "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jf-1", "libraryId": "a"}],
            "preferredServerId": pref, "collectionMatchOverrides": overrides or {}}


def read():
    return json.loads(uis.get_ui_settings().body)


def test_stale_store_keeps_preferred_server_and_matches():
    uis.save_ui_settings_endpoint(UISettings(mediaServers=SERVERS, libraryGroups=[group()]))
    # Library page and Collections page change these through their own endpoints.
    db.set_library_group_collection_overrides("g1", {"jf-1:77": "plex-1:5"})
    gs = db.get_ui_settings()["libraryGroups"]
    gs[0]["preferredServerId"] = "jf-1"
    raw = db.get_ui_settings(); raw["libraryGroups"] = gs; db.save_ui_settings(raw)
    # A tab whose store was loaded before those changes saves settings.
    uis.save_ui_settings_endpoint(UISettings(mediaServers=SERVERS, libraryGroups=[group()], theme="light"))
    g = read()["libraryGroups"][0]
    assert g["preferredServerId"] == "jf-1", g
    assert g["collectionMatchOverrides"] == {"jf-1:77": "plex-1:5"}, g


def test_removing_server_clears_its_entries():
    uis.save_ui_settings_endpoint(UISettings(mediaServers=SERVERS, libraryGroups=[group("jf-1", {"jf-1:77": "plex-1:5", "plex-1:9": "x"})]))
    g = read()["libraryGroups"][0]
    assert g["preferredServerId"] == "jf-1"
    only_plex = [SERVERS[0]]
    uis.save_ui_settings_endpoint(UISettings(mediaServers=only_plex, libraryGroups=[group("jf-1", {})]))
    g = read()["libraryGroups"][0]
    assert g["preferredServerId"] is None, g
    assert g["collectionMatchOverrides"] == {"plex-1:9": "x"}, g


if __name__ == "__main__":
    _harness.run([test_stale_store_keeps_preferred_server_and_matches, test_removing_server_clears_its_entries])
