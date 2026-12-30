"""Item facts for the overlay starter pack (v2.0.3): ratings with their source,
runtime, aspect ratio, subtitle languages, post-credits scenes and awards.

Where each value comes from (first that has it):

  field              Plex                      Jellyfin / Emby         Silo                    then
  -----------------  ------------------------  ----------------------  ----------------------  -------------------------
  imdb_rating        audienceRating/rating     -                       rating_imdb             MDBList (imdb)
                     when its image is imdb://
  tmdb_rating        rating with themoviedb://  -                      rating_tmdb             TMDb user score
  rt_critic (0-100)  rating with                CriticRating            rating_rt_critic        MDBList (tomatoes)
                     rottentomatoes://
  rt_audience        audienceRating with        -                      rating_rt_audience      MDBList (tomatoesaudience)
                     rottentomatoes://
  rt_critic_state    ratingImage ripe/rotten    score >= 60 is fresh
  rt_audience_state  audienceRatingImage        score >= 60 is upright
                     upright/spilled
  runtime (minutes)  duration                   RunTimeTicks            runtime                 TMDb runtime
  aspect_ratio       Media aspectRatio          video stream AspectRatio overlay_summary         -
                                                or Width/Height          .aspect_ratio
  subtitle_language  subtitle streams           Subtitle MediaStreams   subtitles[].language    -
  post_credits       -                          -                       -                       TMDb keywords (movies)
  awards             -                          -                       -                       MDBList, then OMDb (free key)

Values from the media server are read live from the item (one request), then
kept in the item_facts table for a week, so a render normally asks nothing.
Shows have no file, so a show's aspect ratio and subtitles are unknown; its
runtime is the episode length. Everything here is best effort: a failure just
leaves the value unknown and says why in the render log.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

FACTS_MAX_AGE = 7 * 86400
FACTS_VERSION = 3  # bump when what a server's answer gives changes
_TMDB_MAX_AGE = 30 * 86400

RATING_KEYS = ("imdb_rating", "tmdb_rating", "rt_critic", "rt_audience", "rt_critic_state", "rt_audience_state")
FILE_KEYS = ("aspect_ratio", "aspect_ratio_text", "subtitle_language", "subtitles", "subtitle_count",
             "hdr", "hdr_text", "atmos")
RUNTIME_KEYS = ("runtime", "runtime_text")
CREDITS_KEYS = ("post_credits", "post_credits_text")
AWARD_KEYS = ("oscar_wins", "oscar_nominations", "emmy_wins", "emmy_nominations", "golden_globe_wins",
              "award_wins", "award_nominations", "awards_text")
# v2.1.1-beta.15: an episode's own values, for title cards (episode_facts()).
EPISODE_KEYS = ("episode_rating", "episode_rating_source", "air_date", "days_since_air", "episode_flag")
# Every key this module fills, for overlay_engine.needed_data().
ALL_KEYS = set(RATING_KEYS) | set(FILE_KEYS) | set(RUNTIME_KEYS) | set(CREDITS_KEYS) | set(AWARD_KEYS) | set(EPISODE_KEYS)
# Keys read from the media server (the rest come from TMDb or OMDb).
SERVER_KEYS = set(RATING_KEYS) | set(FILE_KEYS) | set(RUNTIME_KEYS)

FRESH_AT = 60


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _num(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v >= 0 else None


def _pct(value: Any) -> Optional[int]:
    v = _num(value)
    return int(round(min(v, 100.0))) if v is not None else None


def runtime_text(minutes: Any) -> Optional[str]:
    """95 -> "1h 35m", 45 -> "45m", 120 -> "2h"."""
    m = _num(minutes)
    if not m:
        return None
    m = int(round(m))
    h, rest = divmod(m, 60)
    if not h:
        return f"{rest}m"
    return f"{h}h {rest}m" if rest else f"{h}h"


# Common aspect ratios and how they're usually written.
_ASPECT_NAMES: List[Tuple[float, str]] = [
    (1.33, "4:3"), (1.37, "1.37:1"), (1.43, "1.43:1"), (1.66, "1.66:1"), (1.78, "16:9"),
    (1.85, "1.85:1"), (1.90, "1.90:1"), (2.00, "2:1"), (2.20, "2.20:1"), (2.39, "2.39:1"), (2.76, "2.76:1"),
]


def parse_aspect(value: Any) -> Optional[float]:
    """"2.35", "16:9", "2.40:1", 1.7777 -> a ratio rounded to 2 decimals."""
    if value in (None, ""):
        return None
    s = str(value).strip().lower().replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)[:/x](\d+(?:\.\d+)?)", s)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return round(a / b, 2) if b else None
    v = _num(s)
    if v is None or v <= 0 or v > 5:
        return None
    return round(v, 2)


def aspect_text(ratio: Any) -> Optional[str]:
    """2.35 -> "2.39:1" (scope is written 2.39 whether files say 2.35 or 2.40)."""
    r = _num(ratio)
    if not r:
        return None
    if 2.30 <= r <= 2.45:
        return "2.39:1"
    best = min(_ASPECT_NAMES, key=lambda p: abs(p[0] - r))
    if abs(best[0] - r) <= 0.03:
        return best[1]
    return f"{r:.2f}:1"


def _language(code: Any) -> Optional[str]:
    if not code:
        return None
    from .media_server.jellyfin_client import JellyfinClient
    raw = str(code).strip().lower().replace("_", "-")
    # BCP 47 ("pt-BR") -> the language part.
    base = raw.split("-", 1)[0]
    return JellyfinClient._normalize_language(base)


def subtitle_fields(languages: List[Any]) -> Dict[str, Any]:
    """subtitle_language (list for rules), subtitles ("EN · ES · FR +2") and
    subtitle_count, from the languages of every subtitle track."""
    seen: List[str] = []
    for code in languages or []:
        lang = _language(code)
        if lang and lang not in seen:
            seen.append(lang)
    if not seen:
        return {}
    shown = " · ".join(x.upper() for x in seen[:3])
    if len(seen) > 3:
        shown += f" +{len(seen) - 3}"
    return {"subtitle_language": seen, "subtitles": shown, "subtitle_count": len(seen)}


def _rt_state(score: Optional[int], kind: str) -> Optional[str]:
    if score is None:
        return None
    if kind == "critic":
        return "fresh" if score >= FRESH_AT else "rotten"
    return "upright" if score >= FRESH_AT else "spilled"


# --------------------------------------------------------------------------
# Reading the media servers
# --------------------------------------------------------------------------

def _plex_image_source(image: Any) -> str:
    s = str(image or "").lower()
    if s.startswith("rottentomatoes://"):
        return "rt"
    if s.startswith("imdb://"):
        return "imdb"
    if s.startswith("themoviedb://"):
        return "tmdb"
    return ""


# v2.1.1-beta.17: HDR format and Dolby Atmos, for the Quality corner starter.
HDR_TEXT = {"dolby_vision": "Dolby Vision", "hdr10plus": "HDR10+", "hdr10": "HDR10", "hlg": "HLG", "sdr": "SDR"}


def hdr_fields(kind: Optional[str], atmos: Optional[bool]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if kind:
        out["hdr"], out["hdr_text"] = kind, HDR_TEXT.get(kind, kind)
    if atmos is not None:
        out["atmos"] = "yes" if atmos else "no"
    return out


def hdr_from_text(text: str) -> Optional[str]:
    """Dolby Vision, HDR10+, HDR10 or HLG named in a stream title or file name."""
    t = str(text or "").lower()
    if re.search(r"dolby ?vision|\bdovi\b|\bdv\b", t):
        return "dolby_vision"
    if re.search(r"hdr10\+|hdr10plus|hdr10 ?plus", t):
        return "hdr10plus"
    if "hlg" in t:
        return "hlg"
    if re.search(r"\bhdr(10)?\b", t):
        return "hdr10"
    return None


def quality_from_path(path: str) -> Dict[str, Any]:
    """HDR and Atmos from a TRaSH-style file name, when the server doesn't say."""
    name = str(path or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    kind = hdr_from_text(name.replace(".", " ").replace("_", " "))
    atmos = True if re.search(r"atmos", name, re.I) else None
    return hdr_fields(kind, atmos)


def from_plex_xml(xml_text: str) -> Dict[str, Any]:
    """Facts from Plex's /library/metadata/{key} answer (movie, show or episode)."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return {}
    el = root.find("Video")
    if el is None:
        el = root.find("Directory")
    if el is None:
        return {}
    out: Dict[str, Any] = {}
    # v2.1.0-beta.6: Plex lists each source's score as a <Rating image=... type=...
    # value=...> child, which is right even when the item's own audienceRating
    # carries one source's number under another's image (a TMDb badge on the
    # Rotten Tomatoes audience score). Those come first; the item's attributes
    # only fill what they don't have.
    for r in el.findall("Rating"):
        src, kind, value = _plex_image_source(r.get("image")), str(r.get("type") or "").lower(), _num(r.get("value"))
        if value is None or not src:
            continue
        img = str(r.get("image")).lower()
        if src == "rt" and kind == "critic":
            out.setdefault("rt_critic", int(round(value * 10)))
            if img.endswith(".ripe") or img.endswith(".certified"):
                out.setdefault("rt_critic_state", "fresh")
            elif img.endswith(".rotten"):
                out.setdefault("rt_critic_state", "rotten")
        elif src == "rt" and kind == "audience":
            out.setdefault("rt_audience", int(round(value * 10)))
            if img.endswith(".upright"):
                out.setdefault("rt_audience_state", "upright")
            elif img.endswith(".spilled"):
                out.setdefault("rt_audience_state", "spilled")
        elif src == "imdb":
            out.setdefault("imdb_rating", round(value, 1))
        elif src == "tmdb":
            out.setdefault("tmdb_rating", round(value, 1))
    from_children = bool(out)
    # rating + ratingImage = critic side, audienceRating + audienceRatingImage = audience side.
    critic_src, aud_src = _plex_image_source(el.get("ratingImage")), _plex_image_source(el.get("audienceRatingImage"))
    if from_children:  # an attribute only fills a gap, and never as TMDb (the mislabelled one)
        critic_src = "" if critic_src == "tmdb" else critic_src
        aud_src = "" if aud_src == "tmdb" else aud_src
    critic, audience = _num(el.get("rating")), _num(el.get("audienceRating"))
    if critic is not None:
        if critic_src == "rt":
            out.setdefault("rt_critic", int(round(critic * 10)))
            img = str(el.get("ratingImage")).lower()
            if img.endswith(".ripe") or img.endswith(".certified"):
                out.setdefault("rt_critic_state", "fresh")
            elif img.endswith(".rotten"):
                out.setdefault("rt_critic_state", "rotten")
        elif critic_src == "imdb":
            out.setdefault("imdb_rating", round(critic, 1))
        elif critic_src == "tmdb":
            out.setdefault("tmdb_rating", round(critic, 1))
    if audience is not None:
        if aud_src == "rt":
            out.setdefault("rt_audience", int(round(audience * 10)))
            img = str(el.get("audienceRatingImage")).lower()
            if img.endswith(".upright"):
                out.setdefault("rt_audience_state", "upright")
            elif img.endswith(".spilled"):
                out.setdefault("rt_audience_state", "spilled")
        elif aud_src == "imdb":
            out.setdefault("imdb_rating", round(audience, 1))
        elif aud_src == "tmdb":
            out.setdefault("tmdb_rating", round(audience, 1))
    duration = _num(el.get("duration"))
    if duration:
        out["runtime"] = int(round(duration / 60000.0))
    media = el.find("Media")
    if media is not None:
        ratio = parse_aspect(media.get("aspectRatio"))
        if ratio:
            out["aspect_ratio"] = ratio
        langs = [s.get("languageTag") or s.get("languageCode") or s.get("language")
                 for s in media.iter("Stream") if s.get("streamType") == "3"]
        out.update(subtitle_fields(langs))
        video = next((st for st in media.iter("Stream") if st.get("streamType") == "1"), None)
        audio = [st for st in media.iter("Stream") if st.get("streamType") == "2"]
        kind = None
        if video is not None:
            text = " ".join(str(video.get(k) or "") for k in ("displayTitle", "extendedDisplayTitle", "title"))
            if str(video.get("DOVIPresent") or "") in ("1", "true"):
                kind = "dolby_vision"
            else:
                kind = hdr_from_text(text)
                trc = str(video.get("colorTrc") or "").lower()
                if not kind and trc == "smpte2084":
                    kind = "hdr10"
                elif not kind and trc == "arib-std-b67":
                    kind = "hlg"
            kind = kind or "sdr"
        atmos = None
        if audio:
            atmos = any("atmos" in " ".join(str(v) for v in st.attrib.values()).lower() for st in audio)
        out.update(hdr_fields(kind, atmos))
    return out


def from_jellyfin_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Facts from a Jellyfin/Emby /Items entry (Fields=MediaStreams). Jellyfin's
    CriticRating is the Rotten Tomatoes critic score; its CommunityRating has no
    fixed source, so it isn't used as IMDb."""
    out: Dict[str, Any] = {}
    critic = _pct(item.get("CriticRating"))
    if critic is not None:
        out["rt_critic"] = critic
    ticks = _num(item.get("RunTimeTicks"))
    if ticks:
        out["runtime"] = int(round(ticks / 10_000_000 / 60))
    langs = []
    for stream in item.get("MediaStreams") or []:
        kind = stream.get("Type")
        if kind == "Video" and "aspect_ratio" not in out:
            ratio = parse_aspect(stream.get("AspectRatio"))
            if not ratio and stream.get("Width") and stream.get("Height"):
                ratio = parse_aspect(f"{stream.get('Width')}:{stream.get('Height')}")
            if ratio:
                out["aspect_ratio"] = ratio
        elif kind == "Subtitle":
            langs.append(stream.get("Language"))
    out.update(subtitle_fields(langs))
    streams = item.get("MediaStreams") or []
    video = next((st for st in streams if st.get("Type") == "Video"), None)
    hdr = None
    if video:
        rng = str(video.get("VideoRangeType") or video.get("VideoRange") or "").lower()
        hdr = ("dolby_vision" if rng.startswith("dovi") else "hdr10plus" if rng == "hdr10plus" else "hdr10" if rng in ("hdr10", "hdr")
               else "hlg" if rng == "hlg" else hdr_from_text(str(video.get("DisplayTitle") or "")) or "sdr")
    audio = [st for st in streams if st.get("Type") == "Audio"]
    atmos = any("atmos" in " ".join(str(st.get(k) or "") for k in ("Profile", "DisplayTitle", "Title")).lower() for st in audio) if audio else None
    out.update(hdr_fields(hdr, atmos))
    return out


def from_silo_detail(detail: Dict[str, Any], admin_item: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Facts from Silo's /catalog/items/{id} (viewer detail) and, for the
    ratings the viewer catalog hides, its admin listing entry. Silo stores RT
    scores as percentages and has no fresh/rotten image."""
    out: Dict[str, Any] = {}
    admin_item = admin_item or {}
    imdb = _num(detail.get("rating_imdb")) if detail.get("rating_imdb") is not None else _num(admin_item.get("rating_imdb"))
    tmdb = _num(detail.get("rating_tmdb")) if detail.get("rating_tmdb") is not None else _num(admin_item.get("rating_tmdb"))
    crit = detail.get("rating_rt_critic") if detail.get("rating_rt_critic") is not None else admin_item.get("rating_rt_critic")
    aud = detail.get("rating_rt_audience") if detail.get("rating_rt_audience") is not None else admin_item.get("rating_rt_audience")
    if imdb:
        out["imdb_rating"] = round(imdb, 1)
    if tmdb:
        out["tmdb_rating"] = round(tmdb, 1)
    if _pct(crit) is not None:
        out["rt_critic"] = _pct(crit)
    if _pct(aud) is not None:
        out["rt_audience"] = _pct(aud)
    runtime = _num(detail.get("runtime"))
    if runtime:
        out["runtime"] = int(round(runtime))
    ratio = parse_aspect((detail.get("overlay_summary") or {}).get("aspect_ratio"))
    if ratio:
        out["aspect_ratio"] = ratio
    langs = [s.get("language") for s in detail.get("subtitles") or [] if isinstance(s, dict)]
    if not langs:
        for v in detail.get("versions") or []:
            langs += [s.get("language") for s in (v.get("subtitle_tracks") or []) if isinstance(s, dict)]
    out.update(subtitle_fields(langs))
    return out


def _fetch_from_server(server_id: str, item_key: str) -> Optional[Dict[str, Any]]:
    """Read the item live from its media server. None when it couldn't be asked."""
    from .media_server import registry
    from .media_server.silo_client import SiloClient
    from .media_server.jellyfin_client import JellyfinClient
    if server_id == "plex-1" or str(server_id).startswith("plex"):
        from .config import settings, plex_session, plex_headers
        if not settings.PLEX_URL:
            return None
        r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{item_key}", headers=plex_headers(), timeout=10)
        r.raise_for_status()
        return from_plex_xml(r.text)
    client = registry.get_client(server_id)
    if client is None:
        return None
    if isinstance(client, SiloClient):
        from .media_server.silo_client import split_key, _url_id
        content_id, _lib = split_key(item_key)
        detail = client._get(f"/catalog/items/{_url_id(content_id)}", profile=True) or {}
        admin = None
        if detail.get("rating_rt_critic") is None or detail.get("rating_rt_audience") is None:
            try:
                admin = client._catalog_item(item_key)
            except Exception:
                admin = None
        return from_silo_detail(detail, admin)
    if isinstance(client, JellyfinClient):
        items = client._fetch_items_by_ids([item_key], fields="MediaStreams,ProviderIds")
        return from_jellyfin_item(items[0]) if items else None
    return None


def _cache_table(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS item_facts (server_id TEXT NOT NULL, item_key TEXT NOT NULL, "
                 "data_json TEXT, fetched_at REAL NOT NULL, PRIMARY KEY (server_id, item_key))")


def server_facts(server_id: str, item_key: str, refresh: bool = False) -> Tuple[Dict[str, Any], str]:
    """The item's facts from its media server, cached for a week. Returns
    (facts, why-empty)."""
    from . import database as db
    if not server_id or not item_key:
        return {}, "no media server item"
    stale = None
    try:
        with db.get_db() as conn:
            _cache_table(conn)
            row = conn.execute("SELECT data_json, fetched_at FROM item_facts WHERE server_id = ? AND item_key = ?",
                               (str(server_id), str(item_key))).fetchone()
        if row:
            stale = json.loads(row["data_json"] or "{}")
            # v2.1.0-beta.6: entries from before Plex's <Rating> children were read
            # (no "_v") are read again, so a mislabelled TMDb score doesn't stay a week.
            if not refresh and stale.get("_v") == FACTS_VERSION and time.time() - float(row["fetched_at"]) < FACTS_MAX_AGE:
                stale.pop("_v", None)
                return stale, ""
            stale.pop("_v", None)
    except Exception:
        stale = None
    try:
        fresh = _fetch_from_server(str(server_id), str(item_key))
    except Exception as e:
        if stale is not None:
            return stale, ""
        return {}, f"couldn't read it from the media server: {e}"
    if fresh is None:
        return (stale or {}), ("" if stale else "media server not set up")
    try:
        with db.get_db() as conn:
            _cache_table(conn)
            conn.execute("INSERT OR REPLACE INTO item_facts (server_id, item_key, data_json, fetched_at) VALUES (?, ?, ?, ?)",
                         (str(server_id), str(item_key), json.dumps({**fresh, "_v": FACTS_VERSION}), time.time()))
    except Exception:
        pass
    return fresh, ""


def forget(server_id: Optional[str] = None, item_keys: Optional[List[str]] = None) -> int:
    """Drop stored facts so the next render reads them again."""
    from . import database as db
    with db.get_db() as conn:
        _cache_table(conn)
        if item_keys:
            cur = conn.executemany("DELETE FROM item_facts WHERE item_key = ?", [(str(k),) for k in item_keys])
        elif server_id:
            cur = conn.execute("DELETE FROM item_facts WHERE server_id = ?", (str(server_id),))
        else:
            cur = conn.execute("DELETE FROM item_facts")
        return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0


# --------------------------------------------------------------------------
# TMDb: post-credits scenes and runtime
# --------------------------------------------------------------------------

# TMDb keyword ids: "duringcreditsstinger" and "aftercreditsstinger".
_DURING_CREDITS = 179431
_AFTER_CREDITS = 179430
_CREDITS_NAMES = {"duringcreditsstinger": "during", "aftercreditsstinger": "after"}


def _tmdb_extra(media_type: str, tmdb_id: Any) -> Tuple[Dict[str, Any], str]:
    """{"post_credits": "during"|"after"|"both"|"none", "runtime": n, "imdb_id": "tt..."}
    for a movie, {"runtime": n, "imdb_id": ...} for a show; stored for 30 days."""
    from . import database as db
    kind = "show" if media_type in ("show", "tv") else "movie"
    key = f"tmdbextra:{kind}:{tmdb_id}"
    stale = None
    try:
        cached = db.get_item_ratings(key)
    except Exception:
        cached = None
    if cached:
        data, fetched_at = cached
        if time.time() - fetched_at < _TMDB_MAX_AGE:
            return data, ""
        stale = data
    try:
        from . import tmdb_client
        out: Dict[str, Any] = {}
        if kind == "movie":
            details = tmdb_client._cached_tmdb_get(f"/movie/{int(tmdb_id)}", {"append_to_response": "keywords"})
            words = (details.get("keywords") or {}).get("keywords") or []
            hits = set()
            for w in words:
                name = str(w.get("name") or "").lower().replace(" ", "")
                if w.get("id") == _DURING_CREDITS or name == "duringcreditsstinger":
                    hits.add("during")
                if w.get("id") == _AFTER_CREDITS or name == "aftercreditsstinger":
                    hits.add("after")
            out["post_credits"] = "both" if len(hits) == 2 else (hits.pop() if hits else "none")
            if _num(details.get("runtime")):
                out["runtime"] = int(details["runtime"])
            if details.get("imdb_id"):
                out["imdb_id"] = details["imdb_id"]
        else:
            details = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}", {"append_to_response": "external_ids"})
            runs = [r for r in (details.get("episode_run_time") or []) if _num(r)]
            if runs:
                out["runtime"] = int(runs[0])
            imdb = (details.get("external_ids") or {}).get("imdb_id")
            if imdb:
                out["imdb_id"] = imdb
    except Exception as e:
        if stale is not None:
            return stale, ""
        return {}, f"TMDb lookup failed: {e}"
    try:
        db.save_item_ratings(key, out, time.time())
    except Exception:
        pass
    return out, ""


def post_credits_text(value: Any) -> Optional[str]:
    return {"during": "During credits", "after": "After credits", "both": "Mid and post credits"}.get(str(value or ""))


# --------------------------------------------------------------------------
# TMDb: one episode (title cards)
# --------------------------------------------------------------------------

_EPISODE_MAX_AGE = 86400  # a season on air gets new episodes and votes
# v2.2.0-beta.33: "TMDb has no such season" (404) is stored too, and trusted this
# long. Before, nothing was stored, so every title card of the season asked TMDb
# again on every run (one season 1,200 times a day in pj's log). After this,
# tmdb_client's own 404 memory (6-24 h) decides when TMDb is really asked again.
_EPISODE_MISSING_MAX_AGE = 6 * 3600


def _tmdb_season(tmdb_id: Any, season: int) -> Tuple[Dict[str, Any], str]:
    """TMDb's season (its episodes) plus the show's status and its first and
    last regular seasons, stored for a day."""
    from . import database as db
    # v2.1.2: "tmdbseason2" (adds first_season/last_season; older entries lack them).
    key = f"tmdbseason2:{tmdb_id}:{season}"
    stale = None
    try:
        cached = db.get_item_ratings(key)
    except Exception:
        cached = None
    if cached:
        data, fetched_at = cached
        if isinstance(data, dict) and "_missing" in data:
            # A stored 404: the same answer as when it was asked.
            if time.time() - fetched_at < _EPISODE_MISSING_MAX_AGE:
                return {}, str(data["_missing"])
        elif time.time() - fetched_at < _EPISODE_MAX_AGE:
            return data, ""
        else:
            stale = data
    try:
        from . import tmdb_client
        details = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}/season/{int(season)}", {})
        show = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}", {})
        regular = sorted(int(x["season_number"]) for x in show.get("seasons") or []
                         if isinstance(x, dict) and isinstance(x.get("season_number"), int) and x["season_number"] > 0)
        data = {
            "episodes": [{"n": e.get("episode_number"), "air_date": e.get("air_date"), "type": e.get("episode_type"),
                          "vote": e.get("vote_average"), "votes": e.get("vote_count")}
                         for e in details.get("episodes") or [] if isinstance(e, dict)],
            "status": show.get("status"), "seasons": show.get("number_of_seasons"),
            "first_season": regular[0] if regular else None, "last_season": regular[-1] if regular else None,
        }
    except Exception as e:  # noqa: BLE001
        if stale is not None:
            return stale, ""
        why = f"TMDb lookup failed: {e}"
        if getattr(e, "status_code", None) == 404:
            # v2.2.0-beta.33: remember it (only 404s: a failed request is asked again),
            # without the address's query (it held the API key, masked).
            why = re.sub(r"\?[^\s)]*", "", why)
            try:
                db.save_item_ratings(key, {"_missing": why}, time.time())
            except Exception:
                pass
        return {}, why
    try:
        db.save_item_ratings(key, data, time.time())
    except Exception:
        pass
    return data, ""


def episode_flag(season: int, episode: int, kind: Optional[str], *, first_episode: int = 1,
                 last_episode: Optional[int] = None, first_season: int = 1, last_season: Optional[int] = None,
                 show_ended: bool = False) -> str:
    """Series premiere, Season premiere, Mid-season finale, Season finale or
    Series finale ("" otherwise). kind is TMDb's episode_type ("standard",
    "mid_season" or "finale"); first/last_episode are the season's lowest and
    highest episode numbers on TMDb; first/last_season the show's first and
    last regular seasons (specials, season 0, never get a flag).

    v2.1.2: a premiere is the season's first episode (the series premiere only
    in the show's first season, whatever its number). A finale is what TMDb
    marks as one, or the season's last episode once the season is over (a
    later season exists, or the show has ended). The last listed episode of a
    season still airing isn't called a finale: more episodes may be added."""
    if season <= 0 or episode <= 0:
        return ""
    if episode == first_episode:
        return "Series premiere" if season == first_season else "Season premiere"
    if kind == "mid_season":
        return "Mid-season finale"
    last = last_episode is not None and episode == last_episode
    season_over = show_ended or (last_season is not None and season < last_season)
    if kind == "finale" or (last and season_over):
        final_season = last_season is None or season >= last_season
        return "Series finale" if show_ended and final_season else "Season finale"
    return ""


def episode_facts(ctx: Dict[str, Any], tmdb_id: Any, server_facts_: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """A title card's episode: its rating (the media server's IMDb or TMDb
    score for the episode, else TMDb's), air date, days since it aired and a
    premiere or finale flag."""
    out: Dict[str, Any] = {}
    for key, name in (("imdb_rating", "IMDb"), ("tmdb_rating", "TMDb")):
        if _num(server_facts_.get(key)) is not None:
            out["episode_rating"], out["episode_rating_source"] = round(float(server_facts_[key]), 1), name
            break
    try:
        season, episode = int(ctx.get("season_number")), int(ctx.get("episode"))
    except (TypeError, ValueError):
        return out, "not an episode"
    if not tmdb_id:
        return out, "" if out else "this show has no TMDb ID"
    data, why = _tmdb_season(tmdb_id, season)
    eps = data.get("episodes") or []
    me = next((e for e in eps if e.get("n") == episode), None)
    if me is None:
        return out, why or "TMDb doesn't list this episode"
    if "episode_rating" not in out and _num(me.get("vote")) and (_num(me.get("votes")) or 0) >= 3:
        out["episode_rating"], out["episode_rating_source"] = round(float(me["vote"]), 1), "TMDb"
    air = str(me.get("air_date") or "")
    if air:
        out["air_date"] = air
        try:
            import datetime as _dt
            out["days_since_air"] = (_dt.date.today() - _dt.date.fromisoformat(air[:10])).days
        except ValueError:
            pass
    numbers = [e.get("n") for e in eps if isinstance(e.get("n"), int) and e.get("n") > 0]
    ended = str(data.get("status") or "") in ("Ended", "Canceled")
    first_season = data.get("first_season") or 1
    last_season = data.get("last_season") or data.get("seasons") or None
    flag = episode_flag(season, episode, me.get("type"), first_episode=min(numbers) if numbers else 1,
                        last_episode=max(numbers) if numbers else None, first_season=int(first_season),
                        last_season=int(last_season) if last_season else None, show_ended=ended)
    if flag:
        out["episode_flag"] = flag
    return out, ""


# --------------------------------------------------------------------------
# OMDb: awards
# --------------------------------------------------------------------------

OMDB_URL = "https://www.omdbapi.com/"


def omdb_key() -> str:
    from .config import settings
    return str(getattr(settings, "OMDB_API_KEY", "") or "")


_BODIES = (("oscar", r"oscars?|academy awards?"), ("emmy", r"(?:primetime )?emmys?(?: awards?)?"),
           ("golden_globe", r"golden globes?(?: awards?)?"))


def _parse_mdblist_awards(low: str) -> Optional[Dict[str, Any]]:
    """MDBList's line (IMDb's summary): "Won: Best Picture (Oscars, 2020). Plus 11
    more wins & 18 nominations." or "Nominated: Best Actor (Oscars, 2020). Plus 3
    wins & 9 nominations." Only the headline award is named, so a count of Oscars
    beyond the first isn't in it. None when the text isn't in this shape."""
    m = re.match(r"\s*(won|nominated)\s*:\s*[^(]*\(([^,)]+)", low)
    if not m:
        return None
    won, body = m.group(1) == "won", m.group(2).strip()
    out: Dict[str, Any] = {"oscar_wins": 0, "oscar_nominations": 0, "emmy_wins": 0, "emmy_nominations": 0,
                           "golden_globe_wins": 0}
    for name, pattern in _BODIES:
        if re.fullmatch(pattern, body):
            if won:
                out[f"{name}_wins"] = 1
            elif f"{name}_nominations" in out:
                out[f"{name}_nominations"] = 1
            break
    more_wins = re.search(r"(\d+) more wins?", low) or re.search(r"(\d+) wins?", low)
    noms = re.search(r"(\d+) (?:more )?nominations?", low)
    out["award_wins"] = (int(more_wins.group(1)) if more_wins else 0) + (1 if won else 0)
    out["award_nominations"] = (int(noms.group(1)) if noms else 0) + (0 if won else 1)
    return out


def parse_awards(text: Any) -> Dict[str, Any]:
    """An awards line from OMDb ("Won 3 Oscars. 160 wins & 335 nominations total",
    "Nominated for 2 Primetime Emmys. 10 wins & 20 nominations total") or from
    MDBList ("Won: Best Picture (Oscars, 2020). Plus 11 more wins & 18 nominations.")."""
    s = str(text or "").strip()
    if not s or s.upper() == "N/A":
        return {}
    low = s.lower()
    mdb = _parse_mdblist_awards(low)
    if mdb is not None:
        return _awards_text(mdb)
    out: Dict[str, Any] = {}

    def grab(pattern: str) -> Optional[int]:
        m = re.search(pattern, low)
        return int(m.group(1)) if m else None

    out["oscar_wins"] = grab(r"won (\d+) oscars?") or 0
    out["oscar_nominations"] = grab(r"nominated for (\d+) oscars?") or 0
    out["emmy_wins"] = grab(r"won (\d+) (?:primetime )?emmys?") or 0
    out["emmy_nominations"] = grab(r"nominated for (\d+) (?:primetime )?emmys?") or 0
    out["golden_globe_wins"] = grab(r"won (\d+) golden globes?") or 0
    wins = grab(r"(\d+) wins?")
    noms = grab(r"(\d+) nominations?")
    out["award_wins"] = wins if wins is not None else (out["oscar_wins"] + out["emmy_wins"] + out["golden_globe_wins"])
    out["award_nominations"] = noms if noms is not None else (out["oscar_nominations"] + out["emmy_nominations"])
    return _awards_text(out)


def _awards_text(out: Dict[str, Any]) -> Dict[str, Any]:
    """Add the short awards_text ("3 Oscars", "Emmy nominee") to parsed awards."""
    if out["oscar_wins"]:
        out["awards_text"] = "Oscar winner" if out["oscar_wins"] == 1 else f"{out['oscar_wins']} Oscars"
    elif out["emmy_wins"]:
        out["awards_text"] = "Emmy winner" if out["emmy_wins"] == 1 else f"{out['emmy_wins']} Emmys"
    elif out["oscar_nominations"]:
        out["awards_text"] = "Oscar nominee"
    elif out["emmy_nominations"]:
        out["awards_text"] = "Emmy nominee"
    elif out["golden_globe_wins"]:
        out["awards_text"] = "Golden Globe winner"
    elif out["award_wins"]:
        out["awards_text"] = f"{out['award_wins']} award wins" if out["award_wins"] > 1 else "Award winner"
    return out


def awards(imdb_id: str) -> Tuple[Dict[str, Any], str]:
    """Awards for an IMDb id from OMDb, stored like MDBList ratings."""
    from . import database as db
    if not imdb_id:
        return {}, "no IMDb ID for this item"
    key = omdb_key()
    if not key:
        return {}, "no OMDb API key in Settings > Overlay data"
    cache_key = f"omdb:{imdb_id}"
    stale = None
    try:
        cached = db.get_item_ratings(cache_key)
    except Exception:
        cached = None
    if cached:
        data, fetched_at = cached
        try:
            from .list_sources import ratings_max_age
            max_age = ratings_max_age()
        except Exception:
            max_age = 30 * 86400
        if time.time() - fetched_at < max_age:
            return data, ""
        stale = data
    try:
        import requests
        from .config import api_user_agent
        r = requests.get(OMDB_URL, params={"i": imdb_id, "apikey": key}, timeout=10,
                         headers={"User-Agent": api_user_agent()})
        r.raise_for_status()
        body = r.json() or {}
        if str(body.get("Response")) == "False":
            err = str(body.get("Error") or "not found")
            if "not found" in err.lower():
                data = {}
            else:
                raise ValueError(err)
        else:
            data = parse_awards(body.get("Awards"))
    except Exception as e:
        from .config import redact_secrets
        if stale is not None:
            return stale, ""
        return {}, f"OMDb lookup failed: {redact_secrets(str(e))}"
    try:
        db.save_item_ratings(cache_key, data, time.time())
    except Exception:
        pass
    return data, ""


def test_omdb_key(api_key: str) -> Dict[str, str]:
    import requests
    from .config import SECRET_MASK
    if api_key == SECRET_MASK:
        api_key = omdb_key()
    if not api_key:
        return {"status": "error", "message": "No key entered"}
    try:
        r = requests.get(OMDB_URL, params={"i": "tt0111161", "apikey": api_key}, timeout=10)
        body = r.json() if r.content else {}
    except Exception:
        return {"status": "error", "message": "Couldn't reach OMDb"}
    if str(body.get("Response")) == "True":
        return {"status": "ok", "message": "Key works"}
    return {"status": "error", "message": str(body.get("Error") or f"OMDb answered {r.status_code}")}


# --------------------------------------------------------------------------
# Filling the overlay context
# --------------------------------------------------------------------------

def _item_server(ctx: Dict[str, Any]) -> Optional[str]:
    server = ctx.get("_item_server_id")
    if server:
        return str(server)
    if ctx.get("episode_rating_key"):
        # A title card: the episode lives on the server it's drawn for.
        target = ctx.get("media_server")
        target = target[0] if isinstance(target, list) and target else target
        if target:
            return str(target)
    if ctx.get("rating_key"):
        try:
            from . import database as db
            return db.get_server_id_for_rating_key(str(ctx["rating_key"]))
        except Exception:
            return None
    return None


def awards_for(media_type: str, tmdb_id: Any, imdb_id: Any) -> Tuple[Dict[str, Any], str]:
    """v2.1.0-beta.5: awards from MDBList when its key is set, else (or when
    MDBList has none) from OMDb. ({}, why) when neither has them."""
    whys = []
    try:
        from . import mdblist_client as mdb
        if mdb.has_key() and (tmdb_id or imdb_id):
            kind = "show" if media_type in ("show", "tv") else "movie"
            text, why = mdb.get_awards(kind, tmdb_id=tmdb_id, imdb_id=imdb_id)
            data = parse_awards(text) if text else {}
            if data:
                return data, ""
            whys.append(why or "MDBList's awards line couldn't be read")
    except Exception as e:  # noqa: BLE001
        whys.append(f"MDBList lookup failed: {e}")
    if omdb_key() or not whys:
        if not imdb_id:
            whys.append("no IMDb ID for this item" if tmdb_id else "this item has no TMDb ID")
        else:
            data, why = awards(imdb_id)
            if data:
                return data, ""
            whys.append(why or "OMDb has no awards for this title")
    if not whys or whys == ["no OMDb API key in Settings > Overlay data"]:
        return {}, "no MDBList or OMDb API key in Settings > Overlay data"
    return {}, "; ".join(whys)


def fill(ctx: Dict[str, Any], wanted: set, notes: Dict[str, str], media_type: str, tmdb_id: Any) -> None:
    """Fill the wanted keys that ctx doesn't have yet. Values already in ctx
    (the preview's example values) win. Never raises."""
    wanted = {k for k in wanted if ctx.get(k) in (None, "", [])}
    if not wanted:
        return
    is_movie = media_type == "movie"
    # 1. The media server: the episode for a title card, else the item.
    if wanted & SERVER_KEYS:
        server = _item_server(ctx)
        key = ctx.get("episode_rating_key") or ctx.get("rating_key")
        facts, why = server_facts(server, str(key)) if server and key else ({}, "not on a media server")
        ctx["_episode_server_facts"] = facts if ctx.get("episode_rating_key") else {}
        # HDR and Atmos from the file name when the server didn't say (Silo).
        if (not facts.get("hdr") or not facts.get("atmos")) and ctx.get("file_paths"):
            named = quality_from_path((ctx.get("file_paths") or [""])[0])
            facts = {**named, **facts}
        for k, v in facts.items():
            if ctx.get(k) in (None, "", []):
                ctx[k] = v
        if why:
            notes["item_facts"] = why
    # 2. Ratings the server didn't have: MDBList, then TMDb.
    if wanted & set(RATING_KEYS):
        try:
            from . import mdblist_client as mdb
            if mdb.has_key() and (ctx.get("imdb_rating") is None or ctx.get("rt_critic") is None
                                  or ctx.get("rt_audience") is None):
                data = mdb.get_ratings(media_type, tmdb_id=tmdb_id, tvdb_id=ctx.get("tvdb_id")) if (tmdb_id or ctx.get("tvdb_id")) else None
                raw = (data or {}).get("raw") or {}
                if ctx.get("imdb_rating") is None and _num(raw.get("imdb")):
                    ctx["imdb_rating"] = round(float(raw["imdb"]), 1)
                if ctx.get("rt_critic") is None and _pct(raw.get("tomatoes")) is not None:
                    ctx["rt_critic"] = _pct(raw["tomatoes"])
                if ctx.get("rt_audience") is None and _pct(raw.get("tomatoesaudience")) is not None:
                    ctx["rt_audience"] = _pct(raw["tomatoesaudience"])
        except Exception as e:
            notes.setdefault("item_facts", f"MDBList lookup failed: {e}")
        if "tmdb_rating" in wanted and ctx.get("tmdb_rating") is None and tmdb_id:
            try:
                from .server_ratings import tmdb_audience_rating
                score = tmdb_audience_rating("movie" if is_movie else "tv", tmdb_id)
                if score is not None:
                    ctx["tmdb_rating"] = score
            except Exception:
                pass
        if ctx.get("rt_critic_state") in (None, ""):
            state = _rt_state(_pct(ctx.get("rt_critic")), "critic")
            if state:
                ctx["rt_critic_state"] = state
        if ctx.get("rt_audience_state") in (None, ""):
            state = _rt_state(_pct(ctx.get("rt_audience")), "audience")
            if state:
                ctx["rt_audience_state"] = state
        missing = sorted(k for k in wanted & {"imdb_rating", "rt_critic", "rt_audience"} if ctx.get(k) is None)
        if missing:
            from . import mdblist_client as mdb
            names = {"imdb_rating": "IMDb", "rt_critic": "Rotten Tomatoes critic", "rt_audience": "Rotten Tomatoes audience"}
            text = " / ".join(names[m] for m in missing)
            notes["ratings_pack"] = (f"no {text} score from the media server or MDBList" if mdb.has_key()
                                     else f"no {text} score from the media server, and no MDBList API key")
    # 3. TMDb: runtime fallback, post-credits, the IMDb id for OMDb.
    need_tmdb = (bool(wanted & set(RUNTIME_KEYS)) and ctx.get("runtime") in (None, "")) \
        or bool(wanted & set(CREDITS_KEYS)) or bool(wanted & set(AWARD_KEYS))
    extra: Dict[str, Any] = {}
    if need_tmdb and tmdb_id:
        extra, why = _tmdb_extra(media_type, tmdb_id)
        if why:
            notes.setdefault("post_credits", why)
    if wanted & set(RUNTIME_KEYS) and ctx.get("runtime") in (None, "") and extra.get("runtime"):
        ctx["runtime"] = extra["runtime"]
    if ctx.get("runtime") not in (None, "") and ctx.get("runtime_text") in (None, ""):
        ctx["runtime_text"] = runtime_text(ctx["runtime"])
    if ctx.get("aspect_ratio") not in (None, "") and ctx.get("aspect_ratio_text") in (None, ""):
        ctx["aspect_ratio_text"] = aspect_text(ctx["aspect_ratio"])
    if wanted & set(FILE_KEYS) and ctx.get("aspect_ratio") in (None, "") and ctx.get("subtitle_language") in (None, [], ""):
        if not is_movie and not ctx.get("episode_rating_key"):
            notes["subtitle_language"] = "a show has no file of its own (use it on movies or title cards)"
    if wanted & set(CREDITS_KEYS):
        if not is_movie:
            notes["post_credits"] = "only movies have post-credits scene data"
        elif not tmdb_id:
            notes["post_credits"] = "this item has no TMDb ID"
        elif extra.get("post_credits"):
            ctx["post_credits"] = extra["post_credits"]
            text = post_credits_text(extra["post_credits"])
            if text:
                ctx["post_credits_text"] = text
    if wanted & set(EPISODE_KEYS):
        if not ctx.get("episode_rating_key") and ctx.get("episode") in (None, ""):
            notes["episode"] = "only title cards have an episode"
        else:
            if "_episode_server_facts" not in ctx:
                server, key = _item_server(ctx), ctx.get("episode_rating_key")
                ctx["_episode_server_facts"] = server_facts(server, str(key))[0] if server and key else {}
            data, why = episode_facts(ctx, tmdb_id, ctx.get("_episode_server_facts") or {})
            for k, v in data.items():
                if ctx.get(k) in (None, ""):
                    ctx[k] = v
            if why:
                notes["episode"] = why
    if wanted & set(AWARD_KEYS):
        imdb_id = ctx.get("imdb_id") or extra.get("imdb_id")
        data, why = awards_for(media_type, tmdb_id, imdb_id)
        for k, v in data.items():
            if ctx.get(k) in (None, ""):
                ctx[k] = v
        if why:
            notes["awards"] = why
