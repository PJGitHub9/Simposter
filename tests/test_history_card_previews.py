"""v2.2.0-beta.28: History keeps up to ten title cards of a run for its
pop-out (backend/history_cards.py), and History thumbnails are 300px."""
import _harness
import io
import json
from pathlib import Path

from PIL import Image

from backend import database as db
from backend.config import HISTORY_THUMBNAIL_DIR


def _jpg(color, size=(1920, 1080)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _record(rating_key="show-1", server_id="plex-1", previews=None, poster=None):
    db.record_poster_history(rating_key, "lib-1", "Show", 2024, None, None, "title_cards_sent",
                             server_id=server_id, piece="title_card", detail="12 title cards",
                             card_previews=previews, poster_data=poster)
    return _last()


def _last():
    with db.get_db() as conn:
        last = conn.execute("SELECT MAX(id) FROM poster_history").fetchone()[0]
    return next(r for r in db.get_poster_history(limit=50) if r["id"] == last)


def test_collector_keeps_the_first_ten_small():
    from backend import history_cards
    c = history_cards.Collector()
    for i in range(12):
        c.add(f"S01E{i + 1:02d}", _jpg((i * 10, 0, 0)))
    p = c.previews(12)
    assert p["total"] == 12 and len(p["cards"]) == 10, p["total"]
    assert p["cards"][0][0] == "S01E01" and p["cards"][-1][0] == "S01E10"
    assert Image.open(io.BytesIO(p["cards"][0][1])).width == history_cards.WIDTH
    assert history_cards.Collector().previews(0) is None


def test_row_shows_its_cards_and_two_servers_share_the_files():
    from backend import history_cards
    c = history_cards.Collector()
    for i in range(3):
        c.add(f"S01E{i + 1:02d}", _jpg((0, i * 40, 0)))
    plex = _record(previews=c.previews(3))
    jelly = _record(server_id="jellyfin-x", previews=c.previews(3))
    assert plex["card_previews"] == {"total": 3, "codes": ["S01E01", "S01E02", "S01E03"]}, plex["card_previews"]
    full = db.get_poster_history_by_id(plex["id"])
    files = db.card_preview_files(full["card_previews_raw"])
    assert len(files) == 3 and files == db.card_preview_files(db.get_poster_history_by_id(jelly["id"])["card_previews_raw"])
    # The first card is the row's thumbnail; every card counts as in use.
    assert Path(full["thumbnail_path"]).name == files[0]
    assert set(files) <= db.get_referenced_history_thumbnails()
    p = history_cards.card_path(full["card_previews_raw"], 2)
    assert p is not None and p.parent == Path(HISTORY_THUMBNAIL_DIR)
    assert history_cards.card_path(full["card_previews_raw"], 3) is None


def test_row_without_cards_has_none():
    row = _record()
    assert row["card_previews"] is None


def test_poster_thumbnail_is_300px():
    db.record_poster_history("m-1", "lib-1", "Movie", 2024, None, None, "sent_to_plex",
                             poster_data=_jpg((1, 2, 3), size=(2000, 3000)))
    full = db.get_poster_history_by_id(_last()["id"])
    assert Image.open(full["thumbnail_path"]).width == 300


def test_old_thumbnails_shrink_once():
    from backend import cache_images
    d = Path(HISTORY_THUMBNAIL_DIR)
    d.mkdir(parents=True, exist_ok=True)
    old = d / "old_abcd1234.jpg"
    buf = io.BytesIO()
    big = Image.new("RGB", (400, 600), (50, 60, 70))
    for x in range(0, 400, 7):
        for y in range(0, 600, 7):
            big.putpixel((x, y), (x % 255, y % 255, 9))
    big.save(buf, "JPEG", quality=80)
    old.write_bytes(buf.getvalue())
    out = cache_images.shrink_history_thumbnails()
    assert out["files"] >= 1, out
    assert Image.open(old).width == 300
    assert cache_images.shrink_history_thumbnails() == {"skipped": True}


if __name__ == "__main__":
    _harness.run([
        test_collector_keeps_the_first_ten_small,
        test_row_shows_its_cards_and_two_servers_share_the_files,
        test_row_without_cards_has_none,
        test_poster_thumbnail_is_300px,
        test_old_thumbnails_shrink_once,
    ])
