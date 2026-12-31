"""v2.1.1: awards season. Nominations before a ceremony, wins and losses after,
from one Wikidata query per award (backend/awards_season.py)."""
import json
import time
from datetime import date

import _harness  # noqa: F401  (sets up the app)
from backend import awards_season as aw
from backend import overlay_engine

# The tests stand in for Wikidata; the simposter-assets file is tested on its own.
_real_data_file = aw._fetch_data_file
aw._fetch_data_file = lambda aset: None


CATS = {"Q100": "Academy Award for Best Picture", "Q101": "Academy Award for Best Director",
        "Q102": "Academy Award for Best Supporting Actor", "Q103": "Academy Award for Best Film Editing"}


def _b(item, cat, won, ceremony, label, day, tmdbm=None, tmdbt=None, imdb=None, who=None):
    w = "http://www.wikidata.org/entity/"
    row = {"item": {"value": w + item}, "who": {"value": w + (who or item)}, "cat": {"value": w + cat},
           "catLabel": {"value": CATS.get(cat, cat)},
           "won": {"value": "1" if won else "0"}, "ceremony": {"value": w + ceremony},
           "ceremonyLabel": {"value": label}, "date": {"value": day + "T00:00:00Z"}}
    for k, v in (("tmdbm", tmdbm), ("tmdbt", tmdbt), ("imdb", imdb)):
        if v:
            row[k] = {"value": v}
    return row


ANSWER = {"results": {"bindings": [
    # A film at the 98th ceremony (2026-03-15): Best Picture (won), Director (lost)
    _b("Q1", "Q100", True, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", imdb="tt30144839"),
    _b("Q1", "Q100", False, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867"),   # also listed as nominated
    # its three producers won Best Picture too: still one award (beta.1 counted four)
    _b("Q1", "Q100", True, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q600"),
    _b("Q1", "Q100", True, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q601"),
    _b("Q1", "Q100", True, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q602"),
    # the director lost: on the person and on the film, one nomination
    _b("Q1", "Q101", False, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q602"),
    _b("Q1", "Q101", False, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867"),
    # two actors for the film in one category: two nominations, one won
    _b("Q1", "Q102", True, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q500"),
    _b("Q1", "Q102", False, "Q98", "98th Academy Awards", "2026-03-15", tmdbm="1054867", who="Q501"),
    # the same film at an older ceremony is ignored once a newer one exists
    _b("Q1", "Q103", True, "Q97", "97th Academy Awards", "2025-03-02", tmdbm="1054867"),
    # another film up for the next ceremony (2027-03-14)
    _b("Q2", "Q100", False, "Q99", "99th Academy Awards", "2027-03-14", tmdbm="999"),
    _b("Q2", "Q101", False, "Q99", "99th Academy Awards", "2027-03-14", tmdbm="999"),
    # broken rows are skipped
    {"item": {"value": "x"}},
]}}


def test_rows_and_values():
    rows = aw.parse_rows(ANSWER)
    assert len(rows) == 12
    idx = aw._index(rows)
    film = idx["movie:1054867"]
    after = aw.values_for(film, date(2026, 4, 24))
    assert after == {"up_for": 4, "won": 2, "lost": 2, "days_since_ceremony": 40,
                     "ceremony_date": "2026-03-15", "ceremony": "98th Academy Awards"}, after
    before = aw.values_for(idx["movie:999"], date(2027, 2, 22))
    assert before == {"up_for": 2, "days_to_ceremony": 20, "ceremony_date": "2027-03-14",
                      "ceremony": "99th Academy Awards"}, before
    assert aw.values_for(idx["movie:999"], date(2027, 3, 14))["days_to_ceremony"] == 0, "the day itself is 'to'"
    assert aw.values_for([], date(2026, 1, 1)) == {"up_for": 0}
    assert idx["imdb:tt30144839"][0]["item"] == "Q1"


def test_fields_and_needs():
    assert aw.is_field("oscars_up_for") and aw.is_field("emmys_days_to_ceremony") and aw.is_field("golden_globes_won")
    assert not aw.is_field("oscar_wins") and not aw.is_field("runtime") and not aw.is_field("nobody_up_for")
    needs = overlay_engine.needed_data([{"type": "text_label", "text": "{oscars_won}",
                                         "conditions": [{"field": "oscars_days_since_ceremony", "op": "exists"}]}])
    assert sorted(needs["awards_season"]) == ["oscars_days_since_ceremony", "oscars_won"]
    q = aw.sparql("Q19020", "2016-01-01")
    assert "wd:Q19020" in q and "P1411" in q and "P166" in q and "P1686" in q and "P805" in q and "2016-01-01" in q
    sets = aw.award_sets()
    assert {"oscars", "emmys", "golden_globes"} <= set(sets), sets
    assert aw._valid_set({"id": "x", "wikidata_award": "Q1; DROP"}) is None, "only a plain Wikidata item id"


def test_fill_uses_the_table_and_the_preview_today():
    rows = aw.parse_rows(ANSWER)
    real = aw.table
    aw.table = lambda award_id, refresh=False, wait=False: ({"rows": rows, "index": aw._index(rows), "fetched_at": time.time()}, "")
    try:
        ctx = {"tmdb_id": 1054867, "media_type": "movie", "today": "2026-04-24"}
        notes = {}
        aw.fill(ctx, ["oscars_won", "oscars_lost"], notes)
        assert ctx["oscars_won"] == 2 and ctx["oscars_lost"] == 2 and "oscars_days_to_ceremony" not in ctx
        ctx = overlay_engine.build_context({"tmdb_id": 999, "media_type": "movie", "today": "2027-02-22"},
                                           elements=[{"type": "text_label", "text": "Up for {oscars_up_for}",
                                                      "conditions": [{"field": "oscars_days_to_ceremony", "op": "lte", "value": 60}]}])
        assert ctx["oscars_up_for"] == 2 and ctx["oscars_days_to_ceremony"] == 20
        assert overlay_engine.check_condition({"field": "oscars_days_to_ceremony", "op": "lte", "value": 60}, ctx)
        line = overlay_engine.data_summary(ctx, [{"type": "text_label", "text": "{oscars_up_for}"}])
        assert "oscars: up for 2, 99th Academy Awards in 20 days" in line, line
        ctx = {"tmdb_id": 5, "media_type": "movie"}
        aw.fill(ctx, ["oscars_up_for", "oscars_won"], {})
        assert ctx["oscars_up_for"] == 0 and "oscars_won" not in ctx, "no nominations: nothing to draw"
        ctx = {"media_type": "movie"}
        notes = {}
        aw.fill(ctx, ["oscars_up_for"], notes)
        assert "no TMDb or IMDb ID" in notes["awards_season"]
    finally:
        aw.table = real


def test_wikidata_down_keeps_the_last_good_copy():
    rows = aw.parse_rows(ANSWER)
    calls = []
    real = aw._fetch_table

    def ok(aset):
        calls.append(aset["wikidata_award"])
        return rows

    def down(aset):
        calls.append("down")
        raise RuntimeError("503")

    aw._tables.clear()
    for f in aw._cache_dir().glob("*.json"):
        f.unlink()
    try:
        aw._fetch_table = ok
        t, why = aw.table("oscars", refresh=True, wait=True)
        assert t and not why and len(t["rows"]) == 12 and calls == ["Q19020"]
        saved = json.loads((aw._cache_dir() / "oscars.json").read_text())
        assert saved["award"] == "Q19020" and len(saved["rows"]) == 12
        aw._fetch_table = down
        t, why = aw.table("oscars", refresh=True, wait=True)
        assert t and len(t["rows"]) == 12 and not why, "the last good copy"
        aw._tables.clear()
        (aw._cache_dir() / "oscars.json").unlink()
        t, why = aw.table("oscars", refresh=True, wait=True)
        assert t is None and "Wikidata couldn't be reached" in why
    finally:
        aw._fetch_table = real
        aw._tables.clear()


def test_a_render_never_waits_on_wikidata():
    """beta.2: a query can take a minute, so renders use what's there and ask
    Wikidata in the background."""
    import threading
    rows = aw.parse_rows(ANSWER)
    gate = threading.Event()
    real = aw._fetch_table

    def slow(aset):
        gate.wait(5)
        return rows

    aw._tables.clear()
    aw._errors.clear()
    for f in aw._cache_dir().glob("*.json"):
        f.unlink()
    try:
        aw._fetch_table = slow
        t0 = time.time()
        t, why = aw.table("emmys")
        assert t is None and "still loading" in why and time.time() - t0 < 1, why
        ctx = {"tmdb_id": 1054867, "media_type": "movie", "_preview": True}
        notes = {}
        aw.fill(ctx, ["emmys_up_for"], notes)
        assert "emmys_up_for" not in ctx and "still loading" in notes["awards_season"]
        gate.set()
        for _ in range(50):
            if "emmys" in aw._tables:
                break
            time.sleep(0.05)
        t, why = aw.table("emmys")
        assert t and len(t["rows"]) == 12 and not why
        # a real render with no answer yet waits for the first one
        aw._tables.clear()
        (aw._cache_dir() / "emmys.json").unlink()
        ctx = {"tmdb_id": 1054867, "media_type": "movie", "today": "2026-04-24"}
        aw.fill(ctx, ["emmys_won"], {})
        assert ctx.get("emmys_won") == 2, ctx
        # an old cache from beta.1 (no category names) is asked again
        (aw._cache_dir() / "oscars.json").write_text(json.dumps({"award": "Q19020", "fetched_at": time.time(), "rows": []}))
        assert aw._load_disk("oscars", aw.award_sets()["oscars"]) is None
    finally:
        gate.set()
        aw._fetch_table = real
        aw._tables.clear()
        aw._errors.clear()


def test_short_errors():
    class R:
        def __init__(self, code, text=""):
            self.status_code, self.text = code, text

    class E(Exception):
        def __init__(self, r):
            self.response = r
    assert "one-minute limit" in aw._short_error(E(R(500, "java.util.concurrent.TimeoutException")))
    assert aw._short_error(E(R(503))) == "HTTP 503"
    assert "slow down" in aw._short_error(E(R(429)))


def test_liberation_sans_falls_back_to_arimo():
    """beta.3: the starters' Liberation Sans isn't on Windows or macOS source
    runs; the preview's font file and the render use Arimo (same design)."""
    from pathlib import Path
    from backend.api import overlay_config as oc
    from backend.templates import universal as u
    assert u._OPEN_SUBSTITUTES[u._normalize_font_token("Liberation Sans")] == ("Arimo-Regular", "Arimo-Bold")
    fake = Path(aw._cache_dir()) / "Arimo.ttf"
    fake.write_bytes(b"\0\1\0\0")
    real_asset, real_sys = u.asset_font_path, oc._system_font_file
    u.asset_font_path = lambda name: fake if name.startswith("Arimo") else None
    oc._system_font_file = lambda name: None
    try:
        resp = oc.api_font_file("Liberation Sans")
        assert Path(resp.path) == fake, resp.path
    finally:
        u.asset_font_path, oc._system_font_file = real_asset, real_sys
        fake.unlink()


def test_ready_made_file_from_simposter_assets():
    """beta.5: the day's file from simposter-assets comes first, in its small
    table format, and gives the same values as Wikidata's answer."""
    from datetime import date as _d
    cats, cers, titles, noms = {}, {}, {}, set()
    for r in aw.parse_rows(ANSWER):
        cats[r["cat"]] = r["cat_label"]
        cers[r["ceremony"]] = [r["ceremony_label"], r["date"]]
        titles[r["item"]] = [r["tmdb_movie"] or "", r["tmdb_tv"] or "", r["imdb"] or ""]
        noms.add((r["item"], r["who"], r["cat"], r["ceremony"], int(r["won"])))
    doc = {"format": 1, "id": "oscars", "award": "Q19020", "updated_at": _d.today().isoformat() + "T07:17:00Z",
           "categories": cats, "ceremonies": cers, "titles": titles, "nominations": [list(n) for n in sorted(noms)]}
    real_text = aw._fetch_text
    asked = []

    def fake_text(url, **kw):
        asked.append(url)
        if url.endswith("data/oscars.json"):
            return json.dumps(doc)
        raise RuntimeError("offline")
    aw._fetch_text = fake_text
    try:
        rows = _real_data_file(aw.award_sets()["oscars"])
        assert rows and any(u.endswith("awards/data/oscars.json") for u in asked)
        idx = aw._index(rows)
        assert aw.values_for(idx["movie:1054867"], _d(2026, 4, 24))["won"] == 2
        assert aw.values_for(idx["movie:1054867"], _d(2026, 4, 24))["lost"] == 2
        doc["award"] = "Q1"
        assert _real_data_file(aw.award_sets()["oscars"]) is None, "another award's file"
        doc["award"], doc["updated_at"] = "Q19020", "2020-01-01T00:00:00Z"
        assert _real_data_file(aw.award_sets()["oscars"]) is None, "too old"
    finally:
        aw._fetch_text = real_text


if __name__ == "__main__":
    _harness.run([test_rows_and_values, test_fields_and_needs, test_fill_uses_the_table_and_the_preview_today,
                  test_wikidata_down_keeps_the_last_good_copy, test_a_render_never_waits_on_wikidata,
                  test_short_errors, test_liberation_sans_falls_back_to_arimo,
                  test_ready_made_file_from_simposter_assets])
