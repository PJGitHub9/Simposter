"""v2.2.0-beta.32: every log line gets one category, one name per service
(Silo's own lines had none on the Logs page), and quieter, clearer lines."""
import io
import logging

import _harness
from backend import log_categories as lc, log_labels
from backend.config import RedactingFormatter, apply_log_level, logger


def test_server_tags_get_their_service():
    assert lc.normalize("[SILO_CLIENT:silo-a21c] Uploaded poster") == ("SILO", "Uploaded poster", "silo-a21c")
    assert lc.normalize("[JELLYFIN_CLIENT:jellyfin-1] x")[0] == "JELLYFIN"
    assert lc.normalize("[MEDIA_SERVER_SEND:silo-a21c] Backdrop sent")[0] == "SILO"
    assert lc.normalize("[WEBHOOK_SYNC:plex-1] Synced")[0] == "PLEX"
    assert lc.normalize("[MEDIA_SERVER_SEND] no id")[0] == "MEDIA_SERVER_SEND"


def test_aliases_and_spaces():
    assert lc.normalize("[LIVE KOMETA] file changed")[0] == "KOMETA"
    assert lc.normalize("[BATCH TV] done")[0] == "BATCH"
    assert lc.normalize("[SONARR_WEBHOOK] got one")[0] == "SONARR"
    assert lc.normalize("[PLEXSEND] sent")[0] == "PLEX"
    assert lc.normalize("[OVERLAY] drew")[0] == "OVERLAY"


def test_untagged_lines_get_a_category_from_their_file():
    assert lc.normalize("Database transaction failed", "database")[0] == "DB"
    assert lc.normalize("Something happened", "unknown_module")[0] == "APP"


def test_formatter_writes_one_category():
    stream = io.StringIO()
    h = logging.StreamHandler(stream)
    h.setFormatter(RedactingFormatter("[%(levelname)s] %(message)s"))
    logger.addHandler(h)
    try:
        logger.info("[SILO_CLIENT:%s] Sent poster to Silo: %s", "silo-1", "Dune (2021)")
        logger.warning("[LIVE KOMETA] changed")
    finally:
        logger.removeHandler(h)
    lines = stream.getvalue().splitlines()
    assert lines[0] == "[INFO] [SILO] [silo-1] Sent poster to Silo: Dune (2021)", lines
    assert lines[1] == "[WARNING] [KOMETA] changed", lines


def test_episode_label_for_sends():
    with log_labels.item("title card for Stags S01E02"):
        assert log_labels.name_for("57469") == "title card for Stags S01E02"
    assert log_labels.current() is None
    assert log_labels.name_for("does-not-exist") == "item does-not-exist"


def test_log_level_from_the_logs_page():
    try:
        assert apply_log_level("debug") == "DEBUG"
        assert logger.getEffectiveLevel() == logging.DEBUG
        assert apply_log_level("nonsense") == "INFO"
    finally:
        apply_log_level("INFO")


def test_overlay_title_has_episode_and_one_year():
    from backend.templates.universal import _item_title
    assert _item_title({"movie_title": "Stags (2024)", "movie_year": "2024"}) == "Stags (2024)"
    assert _item_title({"movie_title": "Stags", "movie_year": "2024", "episode_code": "S01E02"}) == "Stags (2024) S01E02"


if __name__ == "__main__":
    _harness.run([test_server_tags_get_their_service, test_aliases_and_spaces,
                  test_untagged_lines_get_a_category_from_their_file, test_formatter_writes_one_category,
                  test_episode_label_for_sends, test_log_level_from_the_logs_page,
                  test_overlay_title_has_episode_and_one_year])
