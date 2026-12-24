"""v1.9.133: the MediUX import says which title and step it's on, and what it did."""
import _harness
from backend import mediux_follow as mf, mediux_client
from backend.api import mediux_follow as api
from backend.api import activity as a

SETS = [{"set_id": "7", "creator": "bob", "popularity": 5, "poster": {"url": "u"}, "logo": None}]


def test_steps_reported_per_title():
    mediux_client.get_show_sets = lambda t: SETS if t == 1 else []
    def fake_import(*args, **kw):
        mf._step("Sending 3 title card(s)")
        return {"status": "success", "sent": ["poster", "title cards"], "skipped": [], "errors": []}
    old = mf.import_set
    mf.import_set = fake_import
    seen = []
    try:
        mf.apply_to_titles("plex-1", "1", "tv", [{"tmdb_id": 1, "title": "Fallout"}, {"tmdb_id": 2, "title": "Dune"}],
                           ["poster"], "bob", False, on_step=lambda i, n, t: seen.append((i, n, t)))
    finally:
        mf.import_set = old
    assert (0, "Fallout", "Looking for bob's set") in seen
    assert (0, "Fallout", "Using bob's set") in seen
    assert (0, "Fallout", "Sending 3 title card(s)") in seen
    assert (1, "Dune", "Looking for bob's set") in seen
    mf._step("outside a batch")   # no callback set: does nothing


def test_now_and_finish_lines():
    s = {"running": True, "current": "Fallout", "index": 1, "total": 3, "step": "Sending the poster", "sent": 4}
    assert api.batch_now_line(s) == "Fallout (2 of 3): Sending the poster · 4 pieces sent so far"
    assert api.batch_now_line(s, position=False) == "Fallout: Sending the poster · 4 pieces sent so far"
    assert api.batch_now_line({"current": ""}) == ""
    done = {"running": False, "noun": "shows", "sent": 5, "filled": 2,
            "summary": {"applied": 2, "skipped": 1, "no_set": 1},
            "results": [{"status": "ok"}, {"status": "error"}]}
    line = api.batch_finish_line(done)
    assert line.startswith("Done: 2 shows got a set, 1 filled while waiting for a set, 1 skipped")
    assert "5 pieces sent, 2 filled with a preset" in line and "1 title had errors" in line
    assert api.batch_finish_line({"running": False, "noun": "movie", "summary": {"applied": 1, "skipped": 0},
                                  "results": []}) == "Done: 1 movie got a set"
    assert api.batch_finish_line({"running": False, "summary": {"error": "x"}}) == ""


def test_activity_job_uses_lines():
    a._seen_running.clear(); a._finished.clear()
    api._batch_state.update(running=True, done=0, total=1, label="Importing MediUX sets for 1 show", results=[],
                            summary=None, current="Fallout", index=0, step="Looking for bob's set", sent=0,
                            noun="show")
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "mediux-batch"][0]
    assert j["current"] == "Fallout: Looking for bob's set"
    api._batch_state.update(running=False, done=1, sent=3, filled=0, current="", step="",
                            summary={"applied": 1, "skipped": 0}, results=[{"status": "success"}])
    j = [j for j in a.api_activity()["jobs"] if j["id"] == "mediux-batch"][0]
    assert j["summary"] == "Done: 1 show got a set · 3 pieces sent"


if __name__ == "__main__":
    _harness.run([test_steps_reported_per_title, test_now_and_finish_lines, test_activity_job_uses_lines])
