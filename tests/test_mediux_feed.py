"""Task 6: the changed-sets feed reader, strict set reads and the scheduler jobs.
Feed shape copied from a real api.mediux.io response (2026-12-08)."""
import _harness
from datetime import date
from backend import mediux_client as mc


class R:
    def __init__(self, code, body=None):
        self.status_code, self._body = code, body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def day(ids, truncated=False, d="2026-12-07"):
    return {"data": [{"kind": "showSet", "id": i, "title": f"Set #{i}", "creator": {"username": "x"},
                      "updatedAt": d + "T06:10:25.000Z", "entity": {"kind": "show", "id": 1}} for i in ids],
            "meta": {"date": d, "totalItems": len(ids), "truncated": truncated, "previous": None, "next": None}}


def fake_get(pages):
    def _get(path, follow=False):
        d = path.rsplit("/", 1)[1]
        v = pages.get(d, R(200, day([])))
        if isinstance(v, Exception):
            raise v
        return v
    return _get


def test_feed_collects_ids_over_days():
    mc._get = fake_get({"2026-12-06": R(200, day([1, 2])), "2026-12-07": R(200, day([64777]))})
    assert mc.changed_set_ids(date(2026, 12, 6), date(2026, 12, 7)) == {"1", "2", "64777"}


def test_truncated_day_marks_incomplete():
    mc._get = fake_get({"2026-12-07": R(200, day([5], truncated=True))})
    assert mc.changed_set_ids(date(2026, 12, 7), date(2026, 12, 7)) == {"5", mc.FEED_INCOMPLETE}


def test_missing_day_marks_incomplete():
    mc._get = fake_get({"2026-12-07": R(404)})
    assert mc.changed_set_ids(date(2026, 12, 7), date(2026, 12, 7)) == {mc.FEED_INCOMPLETE}


def test_outage_returns_none():
    mc._get = fake_get({"2026-12-07": mc._Failed("MediUX is temporarily unavailable")})
    assert mc.changed_set_ids(date(2026, 12, 6), date(2026, 12, 7)) is None


def test_strict_sets_none_when_disabled_or_failing():
    mc.is_enabled = lambda: False
    assert mc.fetch_sets_now("movie", 603) is None and mc.get_movie_sets(603) == []
    mc.is_enabled = lambda: True

    def boom(mt, tmdb):
        raise mc._Failed("MediUX returned HTTP 500")
    mc._fetch = boom
    assert mc.fetch_sets_now("movie", 604) is None
    assert mc.get_movie_sets(605) == []


def test_strict_sets_skip_cache():
    mc.is_enabled = lambda: True
    mc._paused_until = 0
    mc._fail_streak = 0
    mc._write_cache("movie", 606, [{"set_id": "1", "poster": None, "backdrop": None, "logo": None,
                                    "square_art": None, "thumb": None, "season_posters": {}}])
    mc._fetch = lambda mt, tmdb: [{"set_id": "fresh", "poster": None, "backdrop": None, "logo": None,
                                   "square_art": None, "thumb": None, "season_posters": {}}]
    assert mc.get_movie_sets(606)[0]["set_id"] == "1"
    assert mc.fetch_sets_now("movie", 606)[0]["set_id"] == "fresh"
    assert mc.get_movie_sets(606)[0]["set_id"] == "fresh"  # cache refreshed


def test_scheduler_jobs_follow_rows():
    from backend import scheduler, mediux_follow as mf
    from apscheduler.schedulers.background import BackgroundScheduler
    scheduler._scheduler = BackgroundScheduler()
    try:
        assert scheduler.schedule_mediux_follow() is False
        assert scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_DAILY_JOB) is None
        mf.follow("g", "movie", "tmdb:1", "poster", -1, "9", "bob", "i", False, "T")
        assert scheduler.schedule_mediux_follow() is True
        daily = scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_DAILY_JOB)
        full = scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_FULL_JOB)
        assert daily.kwargs == {"full": False} and full.kwargs == {"full": True}
        m = mf.schedule_minute()
        assert 1 <= m <= 59 and m % 15 and mf.schedule_minute() == m      # random once, then kept
        assert "hour='4'" in str(daily.trigger) and f"minute='{m}'" in str(daily.trigger), str(daily.trigger)
        assert "day_of_week='sun'" in str(full.trigger) and "hour='5'" in str(full.trigger), str(full.trigger)
        assert f"minute='{m}'" in str(full.trigger), str(full.trigger)
        mf.drop("g", "movie", "tmdb:1", "poster")
        assert scheduler.schedule_mediux_follow() is False
        assert scheduler._scheduler.get_job(scheduler.MEDIUX_FOLLOW_FULL_JOB) is None
    finally:
        scheduler._scheduler = None


if __name__ == "__main__":
    _harness.run([test_feed_collects_ids_over_days, test_truncated_day_marks_incomplete,
                  test_missing_day_marks_incomplete, test_outage_returns_none,
                  test_strict_sets_none_when_disabled_or_failing, test_strict_sets_skip_cache,
                  test_scheduler_jobs_follow_rows])
