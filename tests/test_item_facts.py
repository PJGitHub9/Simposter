"""v2.1.0-beta.1: the Ratings & info pills starter overlay and the item facts it
reads (backend/item_facts.py): ratings with their source, runtime, aspect
ratio, subtitles, post-credits scenes and awards, from Plex, Jellyfin/Emby and
Silo, with MDBList, TMDb and OMDb filling gaps."""
import json
from pathlib import Path

import _harness
from _harness import db
from PIL import Image
from backend import item_facts, overlay_engine

PLEX_MOVIE = """<MediaContainer><Video ratingKey="1" type="movie" title="Dune" duration="9300000"
  rating="8.3" ratingImage="rottentomatoes://image.rating.ripe"
  audienceRating="9.0" audienceRatingImage="rottentomatoes://image.rating.upright">
  <Media aspectRatio="2.35" videoResolution="4k"><Part>
    <Stream streamType="1"/><Stream streamType="2" languageTag="en"/>
    <Stream streamType="3" languageTag="en"/><Stream streamType="3" languageCode="spa"/>
    <Stream streamType="3" languageTag="fr"/><Stream streamType="3" languageTag="de"/>
    <Stream streamType="3" languageTag="en"/>
  </Part></Media></Video></MediaContainer>"""


def test_plex_ratings_follow_their_image():
    f = item_facts.from_plex_xml(PLEX_MOVIE)
    assert f["rt_critic"] == 83 and f["rt_critic_state"] == "fresh"
    assert f["rt_audience"] == 90 and f["rt_audience_state"] == "upright"
    assert "imdb_rating" not in f
    assert f["runtime"] == 155 and f["aspect_ratio"] == 2.35
    assert f["subtitle_language"] == ["en", "es", "fr", "de"], f["subtitle_language"]
    assert f["subtitles"] == "EN · ES · FR +1" and f["subtitle_count"] == 4
    imdb = item_facts.from_plex_xml('<MediaContainer><Video audienceRating="7.4" audienceRatingImage="imdb://image.rating" '
                                    'rating="6.1" ratingImage="rottentomatoes://image.rating.rotten"/></MediaContainer>')
    assert imdb["imdb_rating"] == 7.4 and imdb["rt_critic"] == 61 and imdb["rt_critic_state"] == "rotten"
    # Plex's own attribute shows the RT audience number under a TMDb badge; the
    # <Rating> children have each source right (Toy Story: RT audience 92, TMDb 8.0).
    toy = item_facts.from_plex_xml(
        '<MediaContainer><Video audienceRating="9.2" audienceRatingImage="themoviedb://image.rating" rating="10" '
        'ratingImage="rottentomatoes://image.rating.ripe">'
        '<Rating image="imdb://image.rating" value="8.3" type="audience"/>'
        '<Rating image="rottentomatoes://image.rating.ripe" value="10" type="critic"/>'
        '<Rating image="rottentomatoes://image.rating.upright" value="9.2" type="audience"/>'
        '<Rating image="themoviedb://image.rating" value="8.0" type="audience"/></Video></MediaContainer>')
    assert toy["tmdb_rating"] == 8.0 and toy["rt_audience"] == 92 and toy["imdb_rating"] == 8.3, toy
    assert toy["rt_critic"] == 100 and toy["rt_critic_state"] == "fresh" and toy["rt_audience_state"] == "upright"
    show = item_facts.from_plex_xml('<MediaContainer><Directory type="show" duration="2700000"/></MediaContainer>')
    assert show == {"runtime": 45}


def test_jellyfin_and_silo():
    jf = item_facts.from_jellyfin_item({"CriticRating": 91, "CommunityRating": 7.2, "RunTimeTicks": 81_000_000_000,
                                        "MediaStreams": [{"Type": "Video", "Width": 1920, "Height": 800},
                                                         {"Type": "Subtitle", "Language": "eng"},
                                                         {"Type": "Subtitle", "Language": "jpn"}]})
    assert jf["rt_critic"] == 91 and "imdb_rating" not in jf, "CommunityRating has no fixed source"
    assert jf["runtime"] == 135 and jf["aspect_ratio"] == 2.4 and jf["subtitle_language"] == ["en", "ja"]
    silo = item_facts.from_silo_detail(
        {"runtime": 118, "rating_imdb": 7.9, "rating_tmdb": 7.6, "overlay_summary": {"aspect_ratio": "16:9"},
         "subtitles": [{"language": "pt-BR"}, {"language": "en"}]},
        {"rating_rt_critic": 72, "rating_rt_audience": 55})
    assert silo["imdb_rating"] == 7.9 and silo["tmdb_rating"] == 7.6
    assert silo["rt_critic"] == 72 and silo["rt_audience"] == 55, "hidden viewer RT scores come from the admin listing"
    assert silo["aspect_ratio"] == 1.78 and silo["subtitle_language"] == ["pt", "en"]
    assert "rt_critic_state" not in silo  # worked out later from the score


def test_texts():
    assert item_facts.runtime_text(95) == "1h 35m" and item_facts.runtime_text(45) == "45m" and item_facts.runtime_text(120) == "2h"
    assert item_facts.aspect_text(2.35) == "2.39:1" and item_facts.aspect_text(2.4) == "2.39:1"
    assert item_facts.aspect_text(1.78) == "16:9" and item_facts.aspect_text(1.33) == "4:3"
    assert item_facts.aspect_text(1.85) == "1.85:1" and item_facts.aspect_text(1.5) == "1.50:1"
    assert item_facts.parse_aspect("2.40:1") == 2.4 and item_facts.parse_aspect("abc") is None
    a = item_facts.parse_awards("Won 3 Oscars. 160 wins & 335 nominations total")
    assert a["oscar_wins"] == 3 and a["award_wins"] == 160 and a["award_nominations"] == 335 and a["awards_text"] == "3 Oscars"
    b = item_facts.parse_awards("Nominated for 2 Primetime Emmys. 10 wins & 20 nominations total")
    assert b["emmy_nominations"] == 2 and b["awards_text"] == "Emmy nominee"
    assert item_facts.parse_awards("Won 1 Oscar. 5 wins")["awards_text"] == "Oscar winner"
    assert item_facts.parse_awards("N/A") == {}


def test_fill_uses_the_server_then_falls_back():
    calls = []

    def fake_fetch(server_id, key):
        calls.append((server_id, key))
        return {"runtime": 100, "rt_critic": 40}

    real = item_facts._fetch_from_server
    item_facts._fetch_from_server = fake_fetch
    try:
        elements = [{"type": "text_label", "text": "{runtime_text} {rt_critic}%",
                     "conditions": [{"field": "rt_critic_state", "op": "eq", "value": "rotten"}]}]
        ctx = overlay_engine.build_context({"rating_key": "55", "media_type": "movie", "_item_server_id": "plex-1"},
                                           elements=elements)
        assert ctx["runtime_text"] == "1h 40m" and ctx["rt_critic_state"] == "rotten", ctx
        assert overlay_engine.select_elements(elements, ctx), "the rotten pill passes"
        # Cached: a second render asks nothing.
        overlay_engine.build_context({"rating_key": "55", "media_type": "movie", "_item_server_id": "plex-1"},
                                     elements=elements)
        assert calls == [("plex-1", "55")], calls
        # An example value (the preview's) wins over the server.
        ctx = overlay_engine.build_context({"rating_key": "55", "media_type": "movie", "_item_server_id": "plex-1",
                                            "rt_critic": 88}, elements=elements)
        assert ctx["rt_critic_state"] == "fresh"
        summary = overlay_engine.data_summary(ctx, elements)
        assert "item info:" in summary and "Runtime 100" in summary, summary
    finally:
        item_facts._fetch_from_server = real


def test_awards_need_an_omdb_key():
    ctx = {"imdb_id": "tt1", "media_type": "movie"}
    notes = {}
    item_facts.fill(ctx, {"awards_text"}, notes, "movie", None)
    assert "awards_text" not in ctx and "OMDb API key" in notes["awards"], notes


def test_mdblist_awards_lines():
    a = item_facts.parse_awards("Won: Best Picture (Oscars, 2020). Plus 11 more wins & 18 nominations.")
    assert a["oscar_wins"] == 1 and a["award_wins"] == 12 and a["award_nominations"] == 18 and a["awards_text"] == "Oscar winner", a
    b = item_facts.parse_awards("Won: Best Television Series, Drama (Golden Globes, 2024). Plus 11 more wins & 18 nominations.")
    assert b["golden_globe_wins"] == 1 and b["oscar_wins"] == 0 and b["awards_text"] == "Golden Globe winner", b
    c = item_facts.parse_awards("Nominated: Best Actor (Primetime Emmys, 2019). Plus 3 wins & 9 nominations.")
    assert c["emmy_nominations"] == 1 and c["award_wins"] == 3 and c["award_nominations"] == 10 and c["awards_text"] == "Emmy nominee", c
    d = item_facts.parse_awards("Won: Best Film (BAFTA Awards, 2021). Plus 1 more win & 4 nominations.")
    assert d["award_wins"] == 2 and d["awards_text"] == "2 award wins", d


def test_awards_mdblist_first_then_omdb():
    import backend.mdblist_client as mdb
    saved = (mdb.has_key, mdb.get_awards, item_facts.omdb_key, item_facts.awards)
    omdb_calls = []
    item_facts.awards = lambda imdb: omdb_calls.append(imdb) or (item_facts.parse_awards("Won 3 Oscars. 9 wins"), "")
    item_facts.omdb_key = lambda: "k"
    mdb.has_key = lambda: True
    try:
        mdb.get_awards = lambda kind, tmdb_id=None, imdb_id=None: ("Won: Best Picture (Oscars, 2020). Plus 1 more win.", "")
        data, why = item_facts.awards_for("movie", 1, "tt1")
        assert data["awards_text"] == "Oscar winner" and not omdb_calls and not why          # MDBList first
        mdb.get_awards = lambda kind, tmdb_id=None, imdb_id=None: (None, "MDBList has no awards for this title")
        data, why = item_facts.awards_for("movie", 1, "tt1")
        assert data["awards_text"] == "3 Oscars" and omdb_calls == ["tt1"]                   # then OMDb
        item_facts.omdb_key = lambda: ""
        data, why = item_facts.awards_for("movie", 1, "tt1")
        assert data == {} and "MDBList has no awards" in why                                 # MDBList only
        mdb.has_key = lambda: False
        item_facts.omdb_key = lambda: "k"
        data, why = item_facts.awards_for("movie", 1, "tt1")
        assert data["awards_text"] == "3 Oscars"                                             # OMDb only
    finally:
        mdb.has_key, mdb.get_awards, item_facts.omdb_key, item_facts.awards = saved


def test_mdblist_normalize_keeps_awards_from_single_calls_only():
    import backend.mdblist_client as mdb
    one = mdb.normalize({"ratings": [], "awards": "Won: Best Picture (Oscars, 2020)."})
    assert one["awards"].startswith("Won:")
    assert mdb.normalize({"ratings": []})["awards"] is None
    assert "awards" not in mdb.normalize({"ratings": [], "awards": "x"}, batch=True)


def test_post_credits_from_tmdb_keywords():
    import backend.tmdb_client as tc
    real = tc._cached_tmdb_get
    tc._cached_tmdb_get = lambda path, params: {"runtime": 142, "imdb_id": "tt9",
                                                "keywords": {"keywords": [{"id": 179430, "name": "aftercreditsstinger"}]}}
    try:
        ctx = {"media_type": "movie"}
        notes = {}
        item_facts.fill(ctx, {"post_credits_text", "runtime"}, notes, "movie", 603)
        assert ctx["post_credits"] == "after" and ctx["post_credits_text"] == "After credits", ctx
        assert ctx["runtime"] == 142, "TMDb runtime when no server has one"
        ctx = {"media_type": "show"}
        item_facts.fill(ctx, {"post_credits"}, notes, "show", 1399)
        assert "post_credits" not in ctx and "only movies" in notes["post_credits"]
    finally:
        tc._cached_tmdb_get = real


def _bundled_starters_only():
    """Install from the starters that ship with Simposter, not the live copies in
    simposter-assets, which can change at any time (v2.1.10). Returns the undo."""
    from backend.api import overlay_starters
    real = overlay_starters._remote_starters
    overlay_starters._remote_starters = lambda refresh=False: []
    return lambda: setattr(overlay_starters, "_remote_starters", real)


def test_starter_overlay_installs_with_its_own_icons():
    from backend.api import overlay_starters
    path = Path(overlay_starters._STARTER_DIR) / "info_pack.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    starter = data["overlays"][0]
    assert starter["id"] == "starter-info-pills"
    for el in starter["elements"]:
        assert el.get("builtin_image"), el["name"]
        assert overlay_starters._builtin_image(el["builtin_image"]), el["builtin_image"]
        # v2.1.11: the award pill sits on its own along the bottom; the rest queue in two columns.
        assert (el.get("queue") in ("ratings", "info") or el["name"] == "Awards") and el["conditions"]
    assert overlay_starters._builtin_image("../info_pack.json") is None
    assert overlay_starters._builtin_image("../../main.py") is None
    undo = _bundled_starters_only()
    try:
        out = overlay_starters.api_install_starter("starter-info-pills")
    finally:
        undo()
    assert out["missing"] == [], out
    saved = db.get_overlay_config("starter-info-pills")
    assert all(e.get("asset_id") and "builtin_image" not in e for e in saved["elements"])


def test_pills_render_and_queue_without_gaps():
    from backend.api import overlay_starters
    from backend.templates import universal
    undo = _bundled_starters_only()
    try:
        overlay_starters.api_install_starter("starter-info-pills")
    finally:
        undo()
    cfg = db.get_overlay_config("starter-info-pills")
    elements = cfg["elements"]
    ctx = overlay_engine.build_context({"media_type": "movie", "rt_critic": 92, "rt_audience": 40, "runtime": 130,
                                        "imdb_rating": 5.2}, elements=elements)
    selected = overlay_engine.select_elements(elements, ctx)
    names = [e["name"] for e in selected]
    assert names == ["IMDb (low)", "Rotten Tomatoes (fresh)", "RT audience (spilled)", "Runtime"], names
    queued = overlay_engine.queue_placements(selected)
    offsets = sorted(queued[id(e)]["vertical_offset"] for e in selected if e["queue"] == "ratings")
    assert offsets == [30, 121, 212], offsets  # v2.1.11: slimmer pills, one pill plus a small gap apart
    canvas = Image.new("RGBA", (1000, 1500), (40, 40, 40, 255))
    for e in selected:
        canvas = overlay_engine.render_kometa_element(canvas, {**e, **queued[id(e)]}, ctx)
    assert canvas.getpixel((60, 60)) != (40, 40, 40, 255), "a pill is drawn in the top-left corner"
    assert universal is not None


def test_builtin_image_falls_back_to_its_url():
    """v2.1.0-beta.8: simposter-assets' copy of the pills gives each icon layer a
    url too. When the shipped image is missing the url is used, and the layer
    isn't reported missing."""
    from backend.api import overlay_starters
    icon = (Path(overlay_starters._STARTER_DIR) / "images" / "info-pack" / "trophy.png").read_bytes()
    starter = {"id": "starter-url-fallback", "name": "Fallback", "elements": [
        {"type": "image", "name": "a", "builtin_image": "info-pack/gone.png", "url": "https://example.test/trophy.png"},
        {"type": "image", "name": "b", "builtin_image": "info-pack/gone.png"},
    ]}
    real_find, real_dl = overlay_starters._find, overlay_starters.download_remote_image
    overlay_starters._find = lambda i: starter
    overlay_starters.download_remote_image = lambda url: ("trophy.png", icon)
    try:
        out = overlay_starters.api_install_starter("starter-url-fallback", replace=True)
    finally:
        overlay_starters._find, overlay_starters.download_remote_image = real_find, real_dl
    assert out["missing"] == ["gone.png"], out   # only the layer with no url
    saved = db.get_overlay_config("starter-url-fallback")["elements"]
    assert saved[0].get("asset_id") and not saved[1].get("asset_id")


if __name__ == "__main__":
    _harness.run([test_plex_ratings_follow_their_image, test_jellyfin_and_silo, test_texts,
                  test_fill_uses_the_server_then_falls_back, test_awards_need_an_omdb_key, test_mdblist_awards_lines, test_awards_mdblist_first_then_omdb,
                  test_mdblist_normalize_keeps_awards_from_single_calls_only,
                  test_post_credits_from_tmdb_keywords, test_starter_overlay_installs_with_its_own_icons,
                  test_pills_render_and_queue_without_gaps, test_builtin_image_falls_back_to_its_url])
