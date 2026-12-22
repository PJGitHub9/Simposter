"""v1.9.69: title cards changed outside Simposter show in History's Changed
Outside Simposter tab, where Put back and Keep work for them; more logging."""
import _harness
from backend import title_cards as tc, poster_drift
from backend.api import history
import test_title_cards_changed as ch
from test_title_cards_changed import SENT, ON_SERVER, img


def changed():
    ch.setup("list")
    ch.change_on_server(img((30, 30, 220)), "kometa")
    out = tc.check_changed()
    assert out["changed"] == ["Show S01E01 (Plex)"], out


def test_change_is_listed_in_tab():
    changed()
    items = [i for i in history.api_get_poster_drift()["items"] if i["asset_type"] == "title_card"]
    assert len(items) == 1, items
    it = items[0]
    assert (it["server_id"], it["rating_key"], it["title"], it["is_tv"], it["library_id"]) == \
        ("plex-1", "p11", "Show S01E01", True, "2"), it


def test_sent_image_is_the_followed_card():
    changed()
    assert tc.sent_image("plex-1", "p11") == ch.IMAGES["https://img.mediux.io/a.jpg"]


def test_put_back_sends_the_card_and_clears_it():
    changed()
    assert history.api_poster_drift_resend("plex-1", "p11", asset="title_card") == {"status": "ok"}
    assert SENT and SENT[-1] == ("p11", ch.IMAGES["https://img.mediux.io/a.jpg"]), SENT
    assert not tc.changed_list()


def test_keep_servers_stops_reporting():
    changed()
    assert history.api_poster_drift_dismiss("plex-1", "p11", asset="title_card") == {"status": "ok"}
    assert not tc.changed_list() and not SENT
    # The same server card isn't reported again on the next scan
    ch.EPS["plex-1"][0]["stamp"] = "kometa2"
    assert tc.check_changed()["changed"] == []


def test_older_change_gets_named_on_next_scan():
    changed()
    from backend import database as db
    with db.get_db() as c:
        c.execute("UPDATE title_card_sent SET label = NULL")
    assert not tc.changed_list()
    tc.check_changed()
    assert [i["title"] for i in tc.changed_list()] == ["Show S01E01"]


def test_import_plan_logged(caplog=None):
    changed()
    lines = []
    real = tc.logger.info
    tc.logger.info = lambda msg, *a: lines.append(msg % a if a else msg)
    try:
        tc._log_import_plan({1399}, {(1, 1), (1, 2)})
    finally:
        tc.logger.info = real
    assert any("S01E01: bob's card goes out again" in l and "S01E02: no card sent yet" in l for l in lines), lines


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
