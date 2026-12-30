"""v2.3.0-beta.6: library groups. Which libraries belong together, which Radarr or
Sonarr a group gets, and the group's page in four steps."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

import _harness

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


def src(name):
    return (SRC / name).read_text(encoding="utf-8")


def run_ts(name, call):
    """Runs a dependency-free .ts file with node; None where node can't."""
    code = re.sub(r"^import [^\n]*\n", "", src(name), flags=re.M) + f"\nconsole.log(JSON.stringify({call}))"
    with tempfile.NamedTemporaryFile("w", suffix=".ts", delete=False) as f:
        f.write(code)
    try:
        out = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", f.name], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    finally:
        Path(f.name).unlink(missing_ok=True)
    if "bad option" in out.stderr:
        return None
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_the_same_library_has_the_same_key():
    names = ["Movies", "movies-sd", "Films", "Movies4K", "movies-4k", "4k Movies", "TV", "tv-sd", "TV Shows", "Shows", "tv-4k", "4k-tv", "4k Shows"]
    keys = run_ts("components/onboarding/groupProposals.ts", json.dumps(names) + ".map(n => bucketKey({ libraryName: n, libraryId: n, mediaType: /tv|show/i.test(n) ? 'tv' : 'movie' }))")
    if keys is None:
        return
    k = dict(zip(names, keys))
    assert len({k[n] for n in ("Movies", "movies-sd", "Films")}) == 1, k
    assert len({k[n] for n in ("Movies4K", "movies-4k", "4k Movies")}) == 1, k
    assert len({k[n] for n in ("TV", "tv-sd", "TV Shows", "Shows")}) == 1, k
    assert len({k[n] for n in ("tv-4k", "4k-tv", "4k Shows")}) == 1, k
    assert k["Movies"] != k["Movies4K"] and k["TV"] != k["tv-4k"], k


def test_a_new_group_gets_the_radarr_that_fits():
    from backend.arr_client import fitting_arr_id as pick, library_arr_id
    hd, uhd = {"id": "a", "type": "radarr", "name": "Radarr"}, {"id": "b", "type": "radarr", "name": "Radarr 4K"}
    both = [hd, uhd]
    movies, four = {"mediaType": "movie", "name": "Movies"}, {"mediaType": "movie", "name": "4k Movies"}
    assert (pick(movies, both), pick(four, both)) == ("a", "b")
    assert pick(movies, [uhd, hd]) == "a"
    assert pick({"mediaType": "movie", "name": "Best", "members": [{"libraryName": "movies-4k"}]}, both) == "b"
    # One Radarr serves everything, a switched-off one nothing.
    assert pick(four, [hd]) == "a" and pick(movies, [uhd]) == "b"
    assert pick(four, [hd, {**uhd, "enabled": False}]) == "a"
    # A group from before keeps the first one, and a choice always wins.
    assert library_arr_id(four, both) == "a"
    assert library_arr_id({**four, "arrInstanceId": "none"}, both) == ""
    s = src("services/arrWebhook.ts")
    assert "/4k|uhd|2160/i" in s and "is4k(i.name) === four" in s


def test_saving_gives_only_new_groups_the_one_that_fits():
    from fastapi.testclient import TestClient
    from backend import database as db
    from backend.main import app
    hd = {"id": "a", "type": "radarr", "name": "Radarr", "url": "http://radarr", "apiKey": "k", "enabled": True}
    uhd = {**hd, "id": "b", "name": "Radarr 4K", "url": "http://radarr4k"}
    group = lambda i, name: {"id": i, "name": name, "mediaType": "movie", "members": [{"serverId": "j", "libraryId": i, "libraryName": name}]}
    c = TestClient(app)
    def save(groups, arrs, start=None):
        if start is not None:
            db.save_ui_settings({**(db.get_ui_settings() or {}), **start})
        ui = {**c.get("/api/ui-settings").json(), "libraryGroups": groups, "arrInstances": arrs}
        assert c.post("/api/ui-settings", json=ui).status_code == 200
        return {g["id"]: g.get("arrInstanceId") for g in db.get_ui_settings()["libraryGroups"]}
    # "Old 4K" worked with the first Radarr before the update: it stays there. "New 4K" is new.
    old = {"libraryGroups": [group("old", "Old 4K")], "arrInstances": [hd, uhd]}
    assert save([group("old", "Old 4K"), group("new", "New 4K")], [hd, uhd], old) == {"old": "a", "new": "b"}
    # No Radarr until now: nothing to keep, so the 4K group gets the 4K one.
    assert save([group("old", "Old 4K")], [hd, uhd], {"libraryGroups": [group("old", "Old 4K")], "arrInstances": []}) == {"old": "b"}


def test_the_group_page_is_in_order():
    page = src("components/settings/LibraryGroupCard.vue")
    at = [page.index(t) for t in ('title="1. Libraries"', ':title="`2. ${arrLabel}`"', 'title="3. Artwork"', 'title="4. Tag rules"',
                                  'data-setting="Library advanced settings"', 'title="What titles end up with"')]
    assert at == sorted(at), at
    art = page[at[2]:at[3]]
    # Every piece is in step 3, not only the poster.
    assert 'part="poster"' in art and 'part="other"' in art


def test_the_list_answers_the_same_questions():
    table = src("components/settings/LibraryGroupsTable.vue")
    for line in ("Radarr", "Sonarr", "Poster", "Title cards", "Backdrop", "Thumb art"):
        assert f"'{line}'" in table, line
    assert ">Tag rules</span>" in table
    tab = src("views/settings/LibrariesTab.vue")
    assert "route.query.group" in tab and "All library groups" in tab


if __name__ == "__main__":
    _harness.run([test_the_same_library_has_the_same_key, test_a_new_group_gets_the_radarr_that_fits,
                  test_saving_gives_only_new_groups_the_one_that_fits,
                  test_the_group_page_is_in_order, test_the_list_answers_the_same_questions])
