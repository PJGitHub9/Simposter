"""v2.2.0-beta.27 cache trims: title card clean copies shared between servers
(backend/shared_files.py), resend copies at JPEG 90 and linked once
(cache_images.shrink_and_link_renders), and leftover title card bases for
Settings -> Cleanup (title_card_overlays.leftover_bases)."""
import _harness
import io
import os
import shutil
from pathlib import Path

from PIL import Image

from backend import database as db
from backend.config import settings


def _jpg(color, quality=95, size=(400, 225)) -> bytes:
    im = Image.new("RGB", size, color)
    for x in range(0, size[0], 25):
        for y in range(0, size[1], 25):
            im.putpixel((x, y), (x % 255, y % 255, (x + y) % 255))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, subsampling=0)
    return buf.getvalue()


def _cache(name: str) -> Path:
    if name in ("title_card_base", "thumb_base"):
        from backend.kept_files import originals_dir
        shutil.rmtree(originals_dir(name), ignore_errors=True)
        return originals_dir(name)   # config/originals since v2.3.0-beta.15
    d = Path(settings.CONFIG_DIR) / "cache" / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def test_same_card_on_two_servers_is_one_file():
    from backend import title_card_overlays as tco
    d = _cache("title_card_base")
    a, b = _jpg((10, 20, 30)), _jpg((200, 20, 30))
    tco._save_clean("plex-1", "101", a)
    tco._save_clean("jellyfin-x", "abc", a)
    p, j = tco.clean_path("plex-1", "101"), tco.clean_path("jellyfin-x", "abc")
    assert p.stat().st_ino == j.stat().st_ino
    assert len(list((d / "_shared").iterdir())) == 1
    # Plex gets a new image: Jellyfin's copy stays as it was.
    tco._save_clean("plex-1", "101", b)
    assert tco._read_clean("plex-1", "101") == b and tco._read_clean("jellyfin-x", "abc") == a
    # Both records gone: nothing left in _shared.
    tco._delete("jellyfin-x", "abc")
    tco._delete("plex-1", "101")
    assert list((d / "_shared").iterdir()) == []
    assert tco.clean_path("plex-1", "101") is None


def test_existing_identical_copies_are_shared_once():
    from backend import cache_images, shared_files
    d = _cache("title_card_base")
    a, b = _jpg((1, 2, 3)), _jpg((90, 2, 3))
    (d / "plex-1__1.jpg").write_bytes(a)
    (d / "jellyfin-x__1.jpg").write_bytes(a)
    (d / "plex-1__2.jpg").write_bytes(b)
    out = cache_images.share_title_card_bases()
    assert out["files"] == 1 and out["freed"] == len(a), out
    assert (d / "plex-1__1.jpg").stat().st_ino == (d / "jellyfin-x__1.jpg").stat().st_ino
    assert (d / "plex-1__2.jpg").read_bytes() == b
    assert cache_images.share_title_card_bases() == {"skipped": True}
    # Emptied trash leaves shared files nothing links to: prune removes them.
    for f in ("plex-1__1.jpg", "jellyfin-x__1.jpg"):
        os.unlink(d / f)
    assert shared_files.prune(d) == 1


def test_resend_copies_are_quality_90_and_linked():
    from backend import cache_images
    r1, r2 = _cache("poster_renders"), _cache("poster_renders_by_tmdb")
    big, other = _jpg((90, 40, 60), size=(1000, 1500)), _jpg((10, 90, 60), size=(1000, 1500))
    (r1 / "100.jpg").write_bytes(big)
    (r2 / "movie_5.jpg").write_bytes(big)
    (r1 / "200.jpg").write_bytes(other)
    (r2 / "movie_5.json").write_text("{}")
    out = cache_images.shrink_and_link_renders()
    assert out["linked"] == 1 and out["reencoded"] == 2, out
    assert out["after"] < out["before"], out
    assert (r1 / "100.jpg").stat().st_ino == (r2 / "movie_5.jpg").stat().st_ino
    assert (r2 / "movie_5.json").read_text() == "{}"
    q = cache_images.jpeg_quality(Image.open(r1 / "100.jpg"))
    assert q == 90, q
    assert cache_images.shrink_and_link_renders() == {"skipped": True}


def test_quality_90_render_is_never_re_encoded():
    from backend import cache_images
    q90 = _jpg((1, 2, 3), quality=90, size=(800, 1200))
    assert cache_images.shrink_render(q90) == q90
    q95 = _jpg((1, 2, 3), quality=95, size=(800, 1200))
    assert len(cache_images.shrink_render(q95)) < len(q95)


def test_leftover_bases_are_shows_no_longer_in_the_library():
    from backend import title_card_overlays as tco
    _cache("title_card_base")
    with db.get_db() as conn:
        conn.execute("INSERT INTO tv_cache (rating_key, title) VALUES ('show-1', 'Kept')")
        conn.commit()
    for item, show in (("e1", "show-1"), ("e2", "show-gone")):
        tco._save({"server_id": "plex-1", "item_id": item, "show_key": show, "season": 1, "episode": 1})
        tco._save_clean("plex-1", item, _jpg((5, 5, 5)) if item == "e1" else _jpg((6, 6, 6)))
    tco._save_clean("plex-1", "no-record", _jpg((7, 7, 7)))
    names = sorted(p.name for p in tco.leftover_bases())
    assert names == ["plex-1__e2.jpg", "plex-1__no-record.jpg"], names


def test_no_library_scanned_lists_only_copies_without_records():
    from backend import title_card_overlays as tco
    _cache("title_card_base")
    tco._save({"server_id": "plex-1", "item_id": "e9", "show_key": "show-9", "season": 1, "episode": 1})
    tco._save_clean("plex-1", "e9", _jpg((8, 8, 8)))
    assert tco.leftover_bases() == []


def test_no_hard_links_keeps_plain_copies_and_tries_again_later():
    """A disk that can't make hard links (SMB, a Windows folder): copies stay
    separate files, nothing breaks, and the one-time pass runs again on a
    later start (hard links may have been turned on)."""
    from unittest import mock
    from backend import cache_images, shared_files
    from backend import title_card_overlays as tco
    d = _cache("title_card_base")
    a = _jpg((3, 3, 3))
    shared_files._LINKS.clear()

    def no_link(*_a, **_k):
        raise OSError(95, "Operation not supported")

    with mock.patch.object(os, "link", side_effect=no_link):
        tco._save_clean("plex-1", "1", a)
        tco._save_clean("jellyfin-x", "1", a)
        assert tco._read_clean("plex-1", "1") == a and tco._read_clean("jellyfin-x", "1") == a
        assert (d / "plex-1__1.jpg").stat().st_nlink == 1
        assert not [f for f in (d / "_shared").iterdir()] if (d / "_shared").exists() else True
        out = cache_images.share_title_card_bases()
        assert out.get("no_links") is True, out
        r1, r2 = _cache("poster_renders"), _cache("poster_renders_by_tmdb")
        big = _jpg((90, 40, 60), size=(1000, 1500))
        (r1 / "100.jpg").write_bytes(big)
        (r2 / "movie_5.jpg").write_bytes(big)
        out = cache_images.shrink_and_link_renders()
        assert out["reencoded"] == 2 and out["linked"] == 0, out
        tco._delete("plex-1", "1")
        assert tco.clean_path("plex-1", "1") is None and tco._read_clean("jellyfin-x", "1") == a
    # Hard links work on a later start: the passes run again and share the copies.
    shared_files._LINKS.clear()
    tco._save_clean("plex-1", "1", a)
    out = cache_images.share_title_card_bases()
    assert out["files"] == 1, out
    out = cache_images.shrink_and_link_renders()
    assert out["linked"] == 1 and out["reencoded"] == 0, out
    assert cache_images.shrink_and_link_renders() == {"skipped": True}


if __name__ == "__main__":
    _harness.run([
        test_same_card_on_two_servers_is_one_file,
        test_existing_identical_copies_are_shared_once,
        test_resend_copies_are_quality_90_and_linked,
        test_quality_90_render_is_never_re_encoded,
        test_leftover_bases_are_shows_no_longer_in_the_library,
        test_no_library_scanned_lists_only_copies_without_records,
        test_no_hard_links_keeps_plain_copies_and_tries_again_later,
    ])
