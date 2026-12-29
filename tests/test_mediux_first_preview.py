"""v1.9.33: the editor's MediUX first preview (read only) and Apply now."""
import io
import _harness
from PIL import Image
from backend import database as db, mediux_client, custom_posters, poster_mode, overlay_only, design_preset
from backend import mediux_ranking as mr, mediux_first as mx
from backend.api import mediux_follow as api

GID = "group-tv-2"
DRAWN = []
QUEUED = []


def jpeg(color):
    b = io.BytesIO()
    Image.new("RGB", (200, 300), color).save(b, "JPEG")
    return b.getvalue()


def entry(name):
    return {"url": f"https://img.mediux.io/{name}.jpg", "image_id": name}


def show_set(sid, creator, poster=True, seasons=()):
    return {"set_id": sid, "title": f"{creator} set", "creator": creator,
            "poster": entry(f"{creator}-p") if poster else None, "backdrop": None, "logo": None,
            "square_art": None, "thumb": None, "season_posters": {n: entry(f"{creator}-s{n}") for n in seasons},
            "title_cards": {}}


def setup(sets, mode="mediux"):
    DRAWN.clear(); QUEUED.clear()
    poster_mode.group_id_for = lambda s, l, m: GID
    custom_posters.group_members = lambda s, l, m: (GID, [("plex-1", "2")])
    mr.ranking = lambda: ["willtong93", "pejamas"]
    overlay_only._group_auto_generate = lambda s, l, m: {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    # v2.2.0: an unset "If missing" is the library's design preset, scans on or off.
    design_preset.library_preset = lambda s, l, m: {"template_id": "uniformlogo", "preset_id": "simposter-main"}
    overlay_only.preset_name = lambda t, p: "Simposter Main"
    overlay_only._overlay_lists = lambda t, p, s, o: (["ov1"], [])

    def draw(base, opts, template_id="uniformlogo"):
        DRAWN.append(opts["overlay_config_ids"])
        return Image.open(io.BytesIO(base)).convert("RGB")
    overlay_only.render_overlay_only = draw
    custom_posters.download = lambda url, force=False: jpeg("red")
    mediux_client._write_cache("show", 1399, sets)
    mediux_client._get_sets = lambda kind, tmdb, force=False, strict=False: mediux_client._read_cache(kind, tmdb, any_age=True)
    mediux_client.is_enabled = lambda: True  # MediUX first does nothing while MediUX is off
    mx.queue = lambda *a, **k: QUEUED.append((a, k))
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], mode)


def req(season=None, mode="mediux"):
    return api.MediuxFirstPreview(server_id="plex-1", library_id="2", media_type="tv", tmdb_id=1399,
                                  tvdb_id=383203, rating_key="tv-p", season_index=season, mode=mode)


def test_best_ranked_creator_per_piece():
    setup([show_set("p", "pejamas", seasons=(1, 2)), show_set("w", "willtong93", seasons=(1,)),
           show_set("o", "someone", seasons=(3,))])
    r = api.api_mediux_first_preview(req())
    assert r["status"] == "mediux" and r["creator"] == "willtong93" and r["rank"] == 1
    assert r["image_data"].startswith("data:image/jpeg;base64,") and r["overlays"] is False and not DRAWN
    r = api.api_mediux_first_preview(req(2))
    assert r["creator"] == "pejamas" and r["rank"] == 2
    r = api.api_mediux_first_preview(req(3))   # only an unranked creator has it
    assert r["status"] == "template" and r["preset_name"] == "Simposter Main" and "image_data" not in r


def test_overlays_variant_draws_preset_overlays():
    setup([show_set("w", "willtong93")], mode="mediux_overlay")
    r = api.api_mediux_first_preview(req(mode="mediux_overlay"))
    assert r["status"] == "mediux" and r["overlays"] is True and DRAWN == [["ov1"]]


def test_overlay_preset_order_and_choice():
    setup([show_set("w", "willtong93")], mode="mediux_overlay")
    has = {"simposter-main"}
    overlay_only._overlay_lists = lambda t, p, s, o: (["ov1"] if p in has else [], [])
    overlay_only._legacy_overlay = lambda t, p: None
    r = api.api_mediux_first_preview(req(mode="mediux_overlay"))
    assert r["overlay_preset"]["source"] == "auto_generate" and r["overlays"] is True
    # Auto-generate preset without overlays and nothing else known: no overlays, still the MediUX poster
    has.clear()
    DRAWN.clear()
    r = api.api_mediux_first_preview(req(mode="mediux_overlay"))
    assert r["status"] == "mediux" and r["overlay_preset"] is None and r["overlays"] is False and not DRAWN
    # The editor's preset, picked for this title
    has.add("my-preset")
    try:
        api.api_mediux_first_overlay_preset(api.MediuxFirstOverlay(server_id="plex-1", library_id="2", media_type="tv",
                                                                   tmdb_id=1399, tvdb_id=383203, preset_id="nope"))
        assert False, "a preset without overlays is refused"
    except Exception as e:
        assert getattr(e, "status_code", 0) == 400
    assert api.api_mediux_first_overlay_preset(api.MediuxFirstOverlay(
        server_id="plex-1", library_id="2", media_type="tv", tmdb_id=1399, tvdb_id=383203,
        template_id="uniformlogo", preset_id="my-preset")) == {"status": "queued"}
    assert QUEUED[-1][1]["resend"] is True
    r = api.api_mediux_first_preview(req(mode="mediux_overlay"))
    assert r["overlay_preset"]["source"] == "chosen" and r["overlay_preset"]["preset_id"] == "my-preset"


def test_unavailable_and_kept_by_hand():
    setup([show_set("w", "willtong93")])
    mx._mark(GID, "tv", "tmdb:1399", -1, mx.MANUAL)
    r = api.api_mediux_first_preview(req())
    assert r["kept_by_hand"] is True
    real = mediux_client._get_sets
    mediux_client._get_sets = lambda *a, **k: None
    real_read = mediux_client._read_cache
    mediux_client._read_cache = lambda *a, **k: None
    try:
        r = api.api_mediux_first_preview(req())
    finally:
        mediux_client._get_sets = real
        mediux_client._read_cache = real_read
    assert r["status"] == "unavailable"


def test_apply_now_only_for_mediux_first_titles():
    setup([show_set("w", "willtong93")])
    assert api.api_mediux_first_apply(api._Title(server_id="plex-1", library_id="2", media_type="tv",
                                                 tmdb_id=1399, tvdb_id=383203)) == {"status": "queued"}
    assert QUEUED and QUEUED[0][1]["ask_mediux"] is True
    poster_mode.set_manual(GID, "tv", [{"tmdb_id": 1399, "tvdb_id": 383203}], "full")
    try:
        api.api_mediux_first_apply(api._Title(server_id="plex-1", library_id="2", media_type="tv",
                                              tmdb_id=1399, tvdb_id=383203))
        assert False, "should refuse"
    except Exception as e:
        assert getattr(e, "status_code", 0) == 409


def test_editor_mode_change_waits_for_apply():
    """v1.9.35: set in the editor, nothing runs until Apply."""
    setup([show_set("w", "willtong93")], mode="full")
    with db.get_db() as c:
        c.execute("INSERT OR IGNORE INTO tv_cache (rating_key, server_id, library_id, title, year, tmdb_id, tvdb_id) "
                  "VALUES ('tv-p','plex-1','2','Ted Lasso',2020,1399,383203)")
        c.commit()
    QUEUED.clear()
    from backend.api import poster_modes as pm
    pm.api_set_poster_modes(pm.PosterModeSetRequest(group_id=GID, media_type="tv", mode="mediux",
                                                    items=[{"tmdb_id": 1399, "tvdb_id": 383203}],
                                                    wait_for_apply=True))
    assert not QUEUED, QUEUED
    assert mx.is_pending(GID, "tv", "tmdb:1399")
    r = api.api_mediux_first_preview(req())
    assert r["pending"] is True
    # Any automatic run skips it
    out = mx.refresh(GID, "tv", 1399, 383203)
    assert out["skipped"] == "waiting for Apply", out
    # Apply queues an applied run
    api.api_mediux_first_apply(api._Title(server_id="plex-1", library_id="2", media_type="tv", tmdb_id=1399,
                                          tvdb_id=383203))
    assert QUEUED[-1][1]["applied"] is True
    # Outside the editor (Batch Edit, rules) it starts at once, as before
    pm.api_set_poster_modes(pm.PosterModeSetRequest(group_id=GID, media_type="tv", mode="full",
                                                    items=[{"tmdb_id": 1399, "tvdb_id": 383203}]))
    assert not mx.is_pending(GID, "tv", "tmdb:1399")
    QUEUED.clear()
    pm.api_set_poster_modes(pm.PosterModeSetRequest(group_id=GID, media_type="tv", mode="mediux",
                                                    items=[{"tmdb_id": 1399, "tvdb_id": 383203}]))
    assert QUEUED and not mx.is_pending(GID, "tv", "tmdb:1399")


if __name__ == "__main__":
    _harness.run([test_best_ranked_creator_per_piece, test_overlays_variant_draws_preset_overlays,
                  test_overlay_preset_order_and_choice,
                  test_unavailable_and_kept_by_hand, test_apply_now_only_for_mediux_first_titles,
                  test_editor_mode_change_waits_for_apply])
