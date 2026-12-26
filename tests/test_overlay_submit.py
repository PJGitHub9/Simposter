"""v2.1.1-beta.18: Submit to simposter-assets packages an overlay as a starter."""
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import TMP, db, run  # noqa: E402


def _setup():
    from PIL import Image
    os.makedirs(os.path.join(TMP, "assets"), exist_ok=True)
    for name in ("badge4k.png", "logo.png"):
        Image.new("RGBA", (40, 20), (200, 30, 30, 255)).save(os.path.join(TMP, "assets", name))
    db.save_overlay_asset("a4k", "badge4k.png", "assets/badge4k.png", "png", 40, 20)
    db.save_overlay_asset("alogo", "logo.png", "assets/logo.png", "png", 40, 20)
    db.save_overlay_config("mine", "My Corner Badge", [
        {"type": "custom_image", "asset_id": "alogo", "placement": "kometa", "horizontal_align": "right", "vertical_align": "top"},
        {"type": "video_badge", "metadata_field": "video_resolution", "badge_assets": {"4k": "a4k"}},
        {"type": "text_label", "text": "{runtime_text}", "font_family": "Liberation Sans"},
    ], "US", conditions=[], notes="")


def test_package_layout_and_links():
    """v2.1.5: everything in one folder named after the GitHub account."""
    from backend import overlay_submit as sub
    _setup()
    name, body, starter = sub.build_package("mine", {"description": "A corner badge.", "notes": "Mine.", "group": "informative",
                                                     "github": "PJ-Fan", "author": "pj", "author_url": "https://github.com/pj"})
    assert name == "simposter-assets-pj-fan-my-corner-badge.zip"
    zf = zipfile.ZipFile(io.BytesIO(body))
    names = set(zf.namelist())
    d = "starter_overlays/user_submitted/pj-fan/my-corner-badge"
    assert names == {f"{d}/overlay.json", f"{d}/preview.jpg", f"{d}/images/badge4k.png", f"{d}/images/logo.png"}, names
    doc = json.loads(zf.read(f"{d}/overlay.json"))
    o = doc["overlays"][0]
    assert doc["version"] == 1 and o["id"] == "starter-pj-fan-my-corner-badge" and o["group"] == "informative" and "shape" not in o
    assert o["credit"] == {"author": "pj", "url": "https://github.com/pj"} and o["preview"] == f"{d}/preview.jpg"
    els = o["elements"]
    assert "asset_id" not in els[0] and els[0]["url"].endswith(f"/main/{d}/images/logo.png")
    assert "badge_assets" not in els[1] and els[1]["badge_urls"]["4k"].endswith("/badge4k.png")
    assert o["min_version"].startswith("v2.")
    # No name for the credit: the GitHub account and its page.
    _, _, starter = sub.build_package("mine", {"description": "x", "github": "someone"})
    assert starter["credit"] == {"author": "someone", "url": "https://github.com/someone"}


def test_package_needs_description_and_github_name():
    from backend import overlay_submit as sub
    _setup()
    for form, word in (({"github": "pj"}, "description"), ({"description": "x"}, "GitHub"),
                       ({"description": "x", "github": "bad name"}, "GitHub"), ({"description": "x", "github": "-pj"}, "GitHub"),
                       ({"description": "x" * 300, "github": "pj"}, "200"),
                       ({"description": "x", "github": "pj", "author_url": "http://a"}, "https")):
        try:
            sub.build_package("mine", form)
        except ValueError as e:
            assert word in str(e), (word, e)
        else:
            raise AssertionError(form)


def test_preview_sizes():
    from PIL import Image
    from backend import overlay_submit as sub
    _setup()
    assert Image.open(io.BytesIO(sub.preview_jpeg("mine"))).size == (400, 600)
    db.save_overlay_config("card", "Card thing", [{"type": "text_label", "text": "{episode_code}"}], "US", conditions=[], notes="", shape="card")
    assert Image.open(io.BytesIO(sub.preview_jpeg("card"))).size == (800, 450)


if __name__ == "__main__":
    run([test_package_layout_and_links, test_package_needs_description_and_github_name, test_preview_sizes])
