"""Awards season (v2.1.1): nominations before a ceremony, wins and losses after.

For each award a user follows (one starter overlay per award: Oscars, Emmys,
Golden Globes), a poster can show how many nominations the title is up for in
the days before the ceremony, and how many it won and lost after it.

Where the data comes from
-------------------------
First a ready-made file from simposter-assets (awards/data/<id>.json), which
a GitHub job there builds from Wikidata once a day, so Simposter downloads it
in about a second (v2.1.1-beta.5). When that file is missing, for another
Wikidata item or more than 45 days old, Simposter asks Wikidata itself:
Wikidata (free, no key). One SPARQL query per award, at most once a day,
lists every nomination (P1411 "nominated for") and win (P166 "award received")
in the award's categories for ceremonies of the last few years, whether the
statement is on the title itself or on a person "for work" (P1686) the title.
Each statement's ceremony comes from its "statement is subject of" qualifier
(P805, e.g. "98th Academy Awards"), and the ceremony's date from that item's
"point in time" (P585). Titles are matched by TMDb movie ID (P4947), TMDb TV
ID (P4983) or IMDb ID (P345). The table is kept in config/cache/awards/ and the
last good copy is used when Wikidata can't be reached.

Award sets
----------
What to ask Wikidata for each award (its Wikidata item, how many years back)
comes from the simposter-assets repo (awards/index.json and the files it
names), read at most every 10 minutes, so an award can be fixed or added
without a release. The copies in backend/awards/ are the fallback.

Fields (for an award id such as "oscars")
------------------------------------------
  oscars_up_for               nominations at the title's ceremony (its next
                              one, else its latest)
  oscars_won / oscars_lost    wins / nominations not won, once that ceremony
                              has passed (unknown before)
  oscars_days_to_ceremony     days until that ceremony (0 on the day); unknown
                              once it has passed
  oscars_days_since_ceremony  days since it; unknown before it
  oscars_ceremony_date        YYYY-MM-DD
  oscars_ceremony             its name, e.g. "98th Academy Awards"

A title Wikidata lists no nomination for (in the years asked) has
oscars_up_for 0 and nothing else, so its layers don't draw. Every failure
leaves the values unknown and says why in the render log.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import date as _date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import logger, settings

SUFFIXES = ("up_for", "won", "lost", "days_to_ceremony", "days_since_ceremony", "ceremony_date", "ceremony")
FIELD_RE = re.compile(r"^([a-z][a-z0-9_]*?)_(" + "|".join(SUFFIXES) + r")$")
# The award ids the editor knows (frontend/src/services/overlayFields.ts).
KNOWN_IDS = ("oscars", "emmys", "golden_globes")

TABLE_MAX_AGE = 24 * 3600      # v2.1.1-beta.5: once a day (was 12 hours)
DATA_MAX_AGE_DAYS = 45         # a simposter-assets data file older than this is stale
SETS_MAX_AGE = 600
WIKIDATA_URL = "https://query.wikidata.org/sparql"
_REMOTE_BASE = "https://raw.githubusercontent.com/PJGitHub9/simposter-assets/main/awards/"
_BUNDLED = Path(__file__).resolve().parent / "awards"
_SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.json$")
_QID = re.compile(r"^Q\d+$")

_lock = threading.Lock()
_fetch_locks: Dict[str, threading.Lock] = {}
_sets: Optional[Dict[str, Dict[str, Any]]] = None
_sets_checked = 0.0
_tables: Dict[str, Dict[str, Any]] = {}   # award id -> {"fetched_at", "rows", "index"}
_errors: Dict[str, str] = {}               # award id -> why the last ask failed
_loading: set = set()                      # award ids being asked in the background


# --------------------------------------------------------------------------
# Award sets
# --------------------------------------------------------------------------

def _valid_set(data: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(data, dict):
        return None
    aid = str(data.get("id") or "").strip().lower()
    award = str(data.get("wikidata_award") or "").strip()
    if not re.match(r"^[a-z][a-z0-9_]*$", aid) or not _QID.match(award):
        return None
    try:
        years = max(1, min(30, int(data.get("years") or 10)))
    except (TypeError, ValueError):
        years = 10
    return {"id": aid, "name": str(data.get("name") or aid), "wikidata_award": award, "years": years}


def _bundled_sets() -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for path in sorted(_BUNDLED.glob("*.json")):
        if path.name == "index.json":
            continue
        try:
            s = _valid_set(json.loads(path.read_text(encoding="utf-8")))
            if s:
                out[s["id"]] = s
        except Exception as e:
            logger.warning("[AWARDS] Couldn't read %s: %s", path.name, e)
    return out


def _cache_dir() -> Path:
    d = Path(settings.CONFIG_DIR) / "cache" / "awards"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fetch_text(url: str, **kw) -> str:
    import requests
    r = requests.get(url, timeout=kw.get("timeout", 15), headers=kw.get("headers") or {}, params=kw.get("params"))
    r.raise_for_status()
    return r.text


def award_sets(refresh: bool = False) -> Dict[str, Dict[str, Any]]:
    """{id: set} from simposter-assets (at most every 10 minutes, else the last
    good copy on disk), over the bundled ones."""
    global _sets, _sets_checked
    with _lock:
        now = time.time()
        if _sets is not None and not refresh and now - _sets_checked < SETS_MAX_AGE:
            return dict(_sets)
        _sets_checked = now
    merged = _bundled_sets()
    disk = _cache_dir() / "sets.json"
    try:
        names = [n for n in json.loads(_fetch_text(_REMOTE_BASE + "index.json")).get("files", [])
                 if _SAFE_FILE.match(str(n)) and n != "index.json"]
        remote = {}
        for n in names:
            s = _valid_set(json.loads(_fetch_text(_REMOTE_BASE + n)))
            if s:
                remote[s["id"]] = s
        disk.write_text(json.dumps(remote), encoding="utf-8")
        merged.update(remote)
    except Exception as e:
        logger.debug("[AWARDS] No award sets from simposter-assets (%s); using the built-in ones", _short_error(e))
        try:
            merged.update({k: v for k, v in json.loads(disk.read_text(encoding="utf-8")).items() if _valid_set(v)})
        except Exception:
            pass
    with _lock:
        _sets = merged
    return dict(merged)


# --------------------------------------------------------------------------
# Wikidata
# --------------------------------------------------------------------------

def sparql(award_qid: str, since: str) -> str:
    """Every nomination and win in the award's categories at ceremonies on or
    after `since` (YYYY-MM-DD), on the title or on a person for the title."""
    return f"""SELECT ?item ?who ?cat ?catLabel ?won ?ceremony ?ceremonyLabel ?date ?tmdbm ?tmdbt ?imdb WHERE {{
  ?cat (wdt:P31|wdt:P279|wdt:P361) wd:{award_qid} .
  {{ ?item p:P1411 ?st . ?st ps:P1411 ?cat . BIND(?item AS ?who) BIND(0 AS ?won) }}
  UNION {{ ?item p:P166 ?st . ?st ps:P166 ?cat . BIND(?item AS ?who) BIND(1 AS ?won) }}
  UNION {{ ?who p:P1411 ?st . ?st ps:P1411 ?cat ; pq:P1686 ?item . BIND(0 AS ?won) }}
  UNION {{ ?who p:P166 ?st . ?st ps:P166 ?cat ; pq:P1686 ?item . BIND(1 AS ?won) }}
  ?st pq:P805 ?ceremony .
  ?ceremony wdt:P585 ?date .
  FILTER(?date >= "{since}T00:00:00Z"^^xsd:dateTime)
  OPTIONAL {{ ?item wdt:P4947 ?tmdbm }}
  OPTIONAL {{ ?item wdt:P4983 ?tmdbt }}
  OPTIONAL {{ ?item wdt:P345 ?imdb }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}}"""


def _qid(uri: Any) -> str:
    return str(uri or "").rsplit("/", 1)[-1]


def parse_rows(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rows from a SPARQL JSON answer."""
    out = []
    for b in ((data or {}).get("results") or {}).get("bindings") or []:
        v = {k: (b.get(k) or {}).get("value") for k in
             ("item", "who", "cat", "catLabel", "won", "ceremony", "ceremonyLabel", "date", "tmdbm", "tmdbt", "imdb")}
        if not v["item"] or not v["cat"] or not v["ceremony"] or not v["date"]:
            continue
        out.append({"item": _qid(v["item"]), "who": _qid(v["who"] or v["item"]), "cat": _qid(v["cat"]),
                    "cat_label": v["catLabel"] or "",
                    "won": str(v["won"]) in ("1", "true"), "ceremony": _qid(v["ceremony"]),
                    "ceremony_label": v["ceremonyLabel"] or _qid(v["ceremony"]), "date": str(v["date"])[:10],
                    "tmdb_movie": v["tmdbm"], "tmdb_tv": v["tmdbt"], "imdb": v["imdb"]})
    return out


def _index(rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    idx: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        keys = set()
        if r.get("tmdb_movie"):
            keys.add(f"movie:{r['tmdb_movie']}")
        if r.get("tmdb_tv"):
            keys.add(f"show:{r['tmdb_tv']}")
        if r.get("imdb"):
            keys.add(f"imdb:{r['imdb']}")
        for k in keys:
            idx.setdefault(k, []).append(r)
    return idx


def _user_agent() -> str:
    try:
        from .api.version_info import get_current_version
        v = get_current_version()
    except Exception:
        v = "2"
    return f"Simposter/{v} (https://github.com/PJGitHub9/Simposter)"


def expand_data(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rows (as parse_rows() gives them) from a simposter-assets data file
    (awards/data/<id>.json, built daily by its scripts/build_awards.py)."""
    cats = doc.get("categories") or {}
    cers = doc.get("ceremonies") or {}
    titles = doc.get("titles") or {}
    out = []
    for n in doc.get("nominations") or []:
        if not isinstance(n, list) or len(n) != 5:
            continue
        item, who, cat, cer, won = n
        if cer not in cers or item not in titles:
            continue
        tm, tt, imdb = (list(titles[item]) + ["", "", ""])[:3]
        label, day = (list(cers[cer]) + ["", ""])[:2]
        out.append({"item": str(item), "who": str(who), "cat": str(cat), "cat_label": str(cats.get(cat) or ""),
                    "won": bool(won), "ceremony": str(cer), "ceremony_label": str(label or cer), "date": str(day)[:10],
                    "tmdb_movie": tm or None, "tmdb_tv": tt or None, "imdb": imdb or None})
    return out


def _fetch_data_file(aset: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """The day's ready-made file from simposter-assets, or None when it's
    missing, for another Wikidata item or older than DATA_MAX_AGE_DAYS."""
    try:
        doc = json.loads(_fetch_text(f"{_REMOTE_BASE}data/{aset['id']}.json", timeout=20))
    except Exception as e:
        logger.debug("[AWARDS] No ready-made %s file in simposter-assets (%s); asking Wikidata", aset["name"], _short_error(e))
        return None
    if doc.get("format") != 1 or doc.get("award") != aset["wikidata_award"]:
        logger.debug("[AWARDS] simposter-assets' %s file is for another award or format; asking Wikidata", aset["name"])
        return None
    try:
        written = datetime.strptime(str(doc.get("updated_at"))[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    if (_date.today() - written).days > DATA_MAX_AGE_DAYS:
        logger.info("[AWARDS] simposter-assets' %s file is from %s, too old; asking Wikidata", aset["name"], written)
        return None
    rows = expand_data(doc)
    return rows or None


def _fetch_table(aset: Dict[str, Any]) -> List[Dict[str, Any]]:
    since = _date(_date.today().year - aset["years"], 1, 1).isoformat()
    text = _fetch_text(WIKIDATA_URL, timeout=90, params={"query": sparql(aset["wikidata_award"], since), "format": "json"},
                       headers={"Accept": "application/sparql-results+json", "User-Agent": _user_agent()})
    return parse_rows(json.loads(text))


def _short_error(e: Exception) -> str:
    """A short reason: the HTTP status, or the kind of failure (not the whole query URL)."""
    resp = getattr(e, "response", None)
    if resp is not None and getattr(resp, "status_code", None):
        body = ""
        try:
            body = resp.text[:4000]
        except Exception:
            pass
        if "TimeoutException" in body or resp.status_code == 504:
            return "the query ran past Wikidata's one-minute limit"
        if resp.status_code == 429:
            return "Wikidata asked Simposter to slow down"
        return f"HTTP {resp.status_code}"
    name = e.__class__.__name__
    return {"ConnectionError": "can't connect", "ProxyError": "can't connect", "Timeout": "timed out",
            "ReadTimeout": "timed out", "ConnectTimeout": "timed out"}.get(name, str(e)[:120] or name)


CACHE_FORMAT = 2  # v2.1.1-beta.2: rows carry the category's name


def _load_disk(award_id: str, aset: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    disk = _cache_dir() / f"{award_id}.json"
    try:
        saved = json.loads(disk.read_text(encoding="utf-8"))
        if saved.get("award") != aset["wikidata_award"] or saved.get("format") != CACHE_FORMAT:
            return None
        return {"rows": saved["rows"], "index": _index(saved["rows"]), "fetched_at": float(saved["fetched_at"])}
    except Exception:
        return None


def _refresh(award_id: str, aset: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    """Ask Wikidata now (one award at a time). Keeps the last good copy on failure."""
    with _lock:
        lock = _fetch_locks.setdefault(award_id, threading.Lock())
    with lock:
        try:
            t0 = time.time()
            rows = _fetch_data_file(aset)
            source = "simposter-assets"
            if rows is None:
                rows = _fetch_table(aset)
                source = "Wikidata"
            entry = {"rows": rows, "index": _index(rows), "fetched_at": time.time(), "source": source}
            (_cache_dir() / f"{award_id}.json").write_text(json.dumps(
                {"award": aset["wikidata_award"], "format": CACHE_FORMAT, "fetched_at": entry["fetched_at"],
                 "rows": rows}), encoding="utf-8")
            with _lock:
                _tables[award_id] = entry
                _errors.pop(award_id, None)
            if rows:
                logger.info("[AWARDS] %s: %d nomination entries from %s in %.1fs", aset["name"], len(rows), source, time.time() - t0)
            else:
                logger.warning("[AWARDS] %s: Wikidata listed no nominations for %s; its award set (simposter-assets "
                               "awards/) may name the wrong item", aset["name"], aset["wikidata_award"])
            return entry, ""
        except Exception as e:
            why = f"Wikidata couldn't be reached for the {aset['name']} ({_short_error(e)})"
            logger.warning("[AWARDS] %s", why)
            with _lock:
                _errors[award_id] = why
                old = _tables.get(award_id)
                if old:
                    # Keep the last good copy; try again in an hour, not on every render.
                    old["fetched_at"] = time.time() - TABLE_MAX_AGE + 3600
            return old, "" if old else why


def _refresh_in_background(award_id: str, aset: Dict[str, Any]) -> None:
    with _lock:
        if award_id in _loading:
            return
        _loading.add(award_id)

    def run():
        try:
            _refresh(award_id, aset)
        finally:
            with _lock:
                _loading.discard(award_id)
    threading.Thread(target=run, name=f"awards-{award_id}", daemon=True).start()


def table(award_id: str, refresh: bool = False, wait: bool = False) -> Tuple[Optional[Dict[str, Any]], str]:
    """({"rows", "index", "fetched_at"}, "") for an award, or (None, why).

    Nothing waits on a new answer while an older one exists (one query can
    take a minute): an answer older than 12 hours is used while a new one
    loads in the background. With no answer at all yet, wait=True asks now
    (a real render) and wait=False starts it in the background and says it's
    loading (the editor's preview). refresh=True with wait=True asks now
    (the status page). v2.1.1-beta.2."""
    aset = award_sets().get(award_id)
    if not aset:
        return None, f"no award set called {award_id}"
    if refresh and wait:
        return _refresh(award_id, aset)
    with _lock:
        cached = _tables.get(award_id)
    if cached is None:
        cached = _load_disk(award_id, aset)
        if cached is not None:
            with _lock:
                _tables[award_id] = cached
    if cached is None and wait:
        # The very first answer, for a render that isn't the editor's preview.
        return _refresh(award_id, aset)
    if cached is None or refresh or time.time() - cached["fetched_at"] >= TABLE_MAX_AGE:
        _refresh_in_background(award_id, aset)
    if cached is not None:
        return cached, ""
    return None, _errors.get(award_id) or f"the {aset['name']} are still loading from Wikidata (the first time takes up to a minute)"


# --------------------------------------------------------------------------
# Values for one title
# --------------------------------------------------------------------------

def _parse_day(value: Any) -> Optional[_date]:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


# Categories where each nominee is a nomination of their own (two actors from
# one film in Best Supporting Actor are two). In every other category the
# title has one nomination however many people share it (a film's producers
# for Best Picture, two writers for a screenplay).
_PERFORMANCE = re.compile(r"\b(actor|actress|performance|performer|lead|supporting|host)\b", re.I)


def _count(rs: List[Dict[str, Any]]) -> Tuple[int, int]:
    """(nominations, wins) for one title's rows at one ceremony: one per
    category, or one per person in a performance category (v2.1.1-beta.2;
    beta.1 counted every person in every category)."""
    by_cat: Dict[str, List[Dict[str, Any]]] = {}
    for r in rs:
        by_cat.setdefault(r["cat"], []).append(r)
    noms = wins = 0
    for cat_rows in by_cat.values():
        people = {r["who"] for r in cat_rows if r["who"] != r["item"]}
        if people and _PERFORMANCE.search(cat_rows[0].get("cat_label") or ""):
            noms += len(people)
            wins += len({r["who"] for r in cat_rows if r["won"] and r["who"] != r["item"]})
        else:
            noms += 1
            wins += 1 if any(r["won"] for r in cat_rows) else 0
    return noms, wins


def values_for(rows: List[Dict[str, Any]], today: _date) -> Dict[str, Any]:
    """The fields (without the award prefix) for one title's rows: its next
    ceremony if it has one, else its latest."""
    if not rows:
        return {"up_for": 0}
    by_ceremony: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_ceremony.setdefault(r["ceremony"], []).append(r)
    dated = [(d, c) for c, rs in by_ceremony.items() if (d := _parse_day(rs[0]["date"]))]
    upcoming = sorted((d, c) for d, c in dated if d >= today)
    past = sorted(((d, c) for d, c in dated if d < today), reverse=True)
    if not upcoming and not past:
        return {"up_for": 0}
    day, ceremony = upcoming[0] if upcoming else past[0]
    rs = by_ceremony[ceremony]
    noms, wins = _count(rs)
    out: Dict[str, Any] = {"up_for": noms, "ceremony_date": day.isoformat(), "ceremony": rs[0]["ceremony_label"]}
    if day >= today:
        out["days_to_ceremony"] = (day - today).days
    else:
        out["days_since_ceremony"] = (today - day).days
        out["won"] = wins
        out["lost"] = max(0, noms - wins)
    return out


def wanted_awards(keys: List[str]) -> Dict[str, List[str]]:
    """{award id: [field suffixes]} for the context keys a render uses."""
    out: Dict[str, List[str]] = {}
    for k in keys:
        m = FIELD_RE.match(str(k))
        if m:
            out.setdefault(m.group(1), []).append(m.group(2))
    return out


def is_field(key: str) -> bool:
    m = FIELD_RE.match(str(key or ""))
    return bool(m) and (m.group(1) in KNOWN_IDS or m.group(1) in (_sets or {}))


def fill(ctx: Dict[str, Any], keys: List[str], notes: Dict[str, str]) -> None:
    """Fill the awards season keys ctx doesn't have yet (the preview's example
    values win). Never raises."""
    want = wanted_awards([k for k in keys if ctx.get(k) in (None, "")])
    if not want:
        return
    media = "show" if str(ctx.get("media_type") or "").lower() in ("tv", "show", "tv-show", "season", "episode") \
        or ctx.get("poster_level") in ("season", "episode") else "movie"
    tmdb_id = ctx.get("tmdb_id")
    if not tmdb_id and ctx.get("rating_key"):
        try:
            from . import database as db
            tmdb_id = db.get_ids_for_rating_key(str(ctx["rating_key"]))[0]
        except Exception:
            tmdb_id = None
    imdb_id = ctx.get("imdb_id")
    if not tmdb_id and not imdb_id:
        notes["awards_season"] = "this item has no TMDb or IMDb ID"
        return
    today = _parse_day(ctx.get("today")) or _date.today()
    why = []
    for award_id in want:
        entry, err = table(award_id, wait=not ctx.get("_preview"))
        if entry is None:
            why.append(err)
            continue
        rows = []
        for k in ([f"{media}:{tmdb_id}"] if tmdb_id else []) + ([f"imdb:{imdb_id}"] if imdb_id else []):
            rows += entry["index"].get(k, [])
        seen, unique = set(), []
        for r in rows:
            key = (r["cat"], r["who"], r["ceremony"], r["won"])
            if key not in seen:
                seen.add(key)
                unique.append(r)
        for suffix, value in values_for(unique, today).items():
            ctx.setdefault(f"{award_id}_{suffix}", value)
    if why:
        notes["awards_season"] = "; ".join(why)


def status() -> Dict[str, Any]:
    """Each award set with how much Wikidata gave and when (Settings, the docs)."""
    out = []
    for aid, s in sorted(award_sets().items()):
        t = _tables.get(aid)
        out.append({"id": aid, "name": s["name"], "wikidata_award": s["wikidata_award"], "years": s["years"],
                    "nominations": len(t["rows"]) if t else None, "loading": aid in _loading,
                    "source": (t or {}).get("source"),
                    "error": _errors.get(aid),
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t["fetched_at"])) if t else None})
    return {"awards": out}
