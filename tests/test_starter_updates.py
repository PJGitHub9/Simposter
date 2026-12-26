"""v2.1.2: the Starter overlays window says when a starter you added has a
newer version in simposter-assets, so its Replace becomes Update."""
import copy
import _harness
from _harness import db
from backend.api import overlay_starters as st

PUBLISHED = {"id": "starter-test-flags", "name": "Test flags", "shape": "card", "notes": "n",
             "elements": [{"type": "text_label", "text": "NEW", "placement": "kometa", "url": "https://example.invalid/x.png"}]}


def _publish(s):
    st._remote_starters = lambda refresh=False: [copy.deepcopy(s)]
    st.download_remote_image = lambda url: None  # no network


def _listed():
    return next(x for x in st.api_list_starters()["starters"] if x["id"] == PUBLISHED["id"])


def test_update_flag_follows_the_published_starter():
    _publish(PUBLISHED)
    assert _listed()["installed"] is False and _listed()["update_available"] is False
    st.api_install_starter(PUBLISHED["id"])
    assert _listed()["update_available"] is False, "just added"
    # You change your copy: that isn't an update.
    cfg = db.get_overlay_config(PUBLISHED["id"])
    db.save_overlay_config(cfg["id"], cfg["name"], [{**cfg["elements"][0], "text": "MINE"}], shape="card")
    assert _listed()["update_available"] is False
    # The starter is updated in simposter-assets.
    newer = copy.deepcopy(PUBLISHED)
    newer["elements"][0]["text"] = "NEW EPISODE"
    _publish(newer)
    assert _listed()["update_available"] is True
    # Keep mine: not offered again for this version...
    st.api_keep_starter(PUBLISHED["id"])
    assert _listed()["update_available"] is False
    # ...but a later change is.
    newest = copy.deepcopy(newer)
    newest["elements"][0]["font_size"] = 50
    _publish(newest)
    assert _listed()["update_available"] is True
    # Update (replace) takes the new version and clears the flag.
    st.api_install_starter(PUBLISHED["id"], replace=True)
    assert _listed()["update_available"] is False
    assert db.get_overlay_config(PUBLISHED["id"])["elements"][0]["text"] == "NEW EPISODE"


def test_added_before_fingerprints():
    """A copy added before v2.1.2 has no record: it's compared with the starter."""
    old = {**copy.deepcopy(PUBLISHED), "id": "starter-test-old"}
    _publish(old)
    db.save_overlay_config(old["id"], old["name"], [{"type": "text_label", "text": "NEW", "placement": "kometa",
                                                    "asset_id": "abc"}], shape="card")
    assert _listed_id(old["id"])["update_available"] is False, "same layers: up to date (images aside)"
    changed = copy.deepcopy(old)
    changed["elements"][0]["text"] = "NEW EPISODE"
    _publish(changed)
    assert _listed_id(old["id"])["update_available"] is True
    db.save_overlay_config("starter-test-old2", "Old 2", [{"type": "text_label", "text": "OTHER"}])
    old2 = {**copy.deepcopy(PUBLISHED), "id": "starter-test-old2"}
    _publish(old2)
    assert _listed_id("starter-test-old2")["update_available"] is True, "differs and no record: offered"


def _listed_id(i):
    return next(x for x in st.api_list_starters()["starters"] if x["id"] == i)


if __name__ == "__main__":
    tests = [test_update_flag_follows_the_published_starter, test_added_before_fingerprints]
    for t in tests:
        t()
    print(f"{len(tests)}/{len(tests)} passed")
