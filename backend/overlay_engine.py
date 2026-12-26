"""Overlay engine v2: element selection and Kometa-style placement.

Step 1 of the Kometa overlay plan (ai_repo/simposter/kometa-overlay-config-plan.md).
Everything here is opt-in per element; an element without any of these keys
renders exactly as before.

Selection (select_elements):
  - conditions: [{"field", "op", "value"}], all must pass. Fields are read from
    the overlay metadata ("data context"); "filepath" checks every media file
    path a scan stored, "label" checks the item's labels.
  - group + weight: of the elements that passed, only the highest weight in each
    group renders (Kometa's group/weight).
  - suppress: names of elements to drop when this element renders (Kometa's
    suppress_overlays).

Placement (render_kometa_element), used when element["placement"] == "kometa":
  - horizontal_align / vertical_align + horizontal_offset / vertical_offset in
    Kometa's 1000x1500 coordinate space (ints, or "10%" strings), scaled to the
    real canvas at render time.
  - optional back box: back_color, back_width, back_height, back_radius,
    back_padding, back_align, back_line_color, back_line_width.
  - content: an uploaded asset (asset_id), an external image (url) or text with
    {variable} placeholders filled from the data context.
"""

from __future__ import annotations

import re
from datetime import date as _date, datetime as _datetime
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

KOMETA_W = 1000
# Three-letter language codes media servers use -> two letters (audio_language_text).
_LANG3 = {"eng": "en", "spa": "es", "fre": "fr", "fra": "fr", "ger": "de", "deu": "de", "ita": "it", "jpn": "ja",
          "kor": "ko", "chi": "zh", "zho": "zh", "por": "pt", "rus": "ru", "dut": "nl", "nld": "nl", "swe": "sv",
          "nor": "no", "dan": "da", "fin": "fi", "pol": "pl", "tur": "tr", "hin": "hi", "ara": "ar", "heb": "he",
          "tha": "th", "ces": "cs", "cze": "cs", "hun": "hu", "gre": "el", "ell": "el", "und": "und"}
KOMETA_H = 1500

# {name} or {name%} / {name#} / {name/} (Kometa's number formats, see _format_value).
_VAR_RE = re.compile(r"\{([A-Za-z0-9_.]+)([%#/]?)\}")


# --------------------------------------------------------------------------
# Data context
# --------------------------------------------------------------------------

_RESOLUTION_ALIASES = {
    "4k": "4k", "2160": "4k", "2160p": "4k", "uhd": "4k",
    "1080": "1080p", "1080p": "1080p", "1080i": "1080p", "fhd": "1080p",
    "720": "720p", "720p": "720p", "hd": "720p",
    "576": "sd", "576p": "sd", "480": "sd", "480p": "sd", "sd": "sd",
}


def normalize_resolution(value: Any) -> Optional[str]:
    """Plex says "4k"/"1080"/"720"/"sd"; Jellyfin may say "2160p". Map both to
    one vocabulary: 4k, 1080p, 720p, sd."""
    if value is None:
        return None
    key = str(value).strip().lower()
    return _RESOLUTION_ALIASES.get(key, key or None)


_LIST_FIELDS = ("list", "lists", "mdblist_list")


def _rating_field_names() -> set:
    from .mdblist_client import RATING_FIELDS
    return set(RATING_FIELDS) | {"user_rating"}


# Maintainerr removal dates (backend/maintainerr_data.py): Show when fields and
# text values. The fields use "removal_*" names, the text values "leaving_*", so
# {leaving_date} ("Nov 12") never collides with the removal_date field (ISO).
MAINTAINERR_FIELDS = {"removal_date", "days_until_removal", "maintainerr_collection"}
MAINTAINERR_TEXT_KEYS = {"leaving", "leaving_date", "leaving_day", "leaving_days"} | MAINTAINERR_FIELDS


def _fill_maintainerr(ctx: Dict[str, Any], notes: Dict[str, str]) -> None:
    """Removal date and leaving values for the item, from the Maintainerr snapshot.
    Values already in ctx (the preview's example values) win."""
    if ctx.get("removal_date") not in (None, "") or ctx.get("leaving") not in (None, ""):
        return
    from . import maintainerr_client as mc
    if not mc.is_configured():
        notes["removal_date"] = "Maintainerr not set up (Settings → Ratings & Lists)"
        return
    from . import maintainerr_data as md
    try:
        md.ensure_fresh()
        tmdb_id, tvdb_id, media_type = _item_ids(ctx)
        if tvdb_id in (None, "") and ctx.get("tvdb_id"):
            tvdb_id = ctx.get("tvdb_id")
        match = None
        if ctx.get("episode_rating_key"):
            # A title card: the episode's own collections, then its season's and show's.
            server = ctx.get("media_server")
            server = server[0] if isinstance(server, list) and server else server
            match = md.lookup_episode(ctx["episode_rating_key"], str(server or "") or None)
        if not match:
            match = md.lookup(ctx.get("rating_key"), tmdb_id, tvdb_id, media_type)
    except Exception as e:
        notes["removal_date"] = f"Maintainerr lookup failed: {e}"
        return
    if not match:
        why = "not in any Maintainerr collection"
        err = md.status().get("last_error")
        if err:
            why += f" (Maintainerr not reachable: {err})"
        notes["removal_date"] = why
        return
    today = _parse_date(ctx.get("today")) or _date.today()
    ctx.update(md.format_leaving(md.local_date(match["deletion"]), today))
    ctx["maintainerr_collection"] = list(match["collections"])


# Seerr requests (backend/seerr_data.py): who asked for the title.
# {requested_by} is the first requester; the "requested_by" rule field matches
# anyone who requested it.
SEERR_FIELDS = {"requested_by", "request_count", "days_since_request", "approved_by", "seerr_status", "requested_4k",
                "requested_season_count", "season_requested"}
SEERR_TEXT_KEYS = SEERR_FIELDS | {"requested_by_all", "requested_date", "requested_seasons"}
# Image source for an image layer, or the image next to a text layer.
SEERR_AVATAR_SOURCE = "seerr_avatar"
# A Kometa-placed image layer can show the title's own logo (v2.1.1-beta.8):
# its TV network (TMDb's first network), where it streams (TMDb's first
# subscription service in the layer's streaming_region), or both side by side
# (streaming first; once when they're the same, like a Netflix original).
# v2.1.6: the logos are TMDb's own (the network's and the watch provider's
# logo_path), no longer simposter-assets' copies. No logo, no layer.
LOGO_SOURCES = ("network_logo", "streaming_logo", "streaming_network_logos")


def _uses_seerr_avatar(element: Dict[str, Any]) -> bool:
    return str(element.get("image_source") or "") == SEERR_AVATAR_SOURCE


def _days_since(iso: Any, today: Any) -> Optional[int]:
    start, end = _parse_date(iso), _parse_date(today) or _date.today()
    return max(0, (end - start).days) if start else None


# v1.9.162: collection posters never get overlays (pj: "collections shouldn't
# have overlays"). A render whose options carry NO_OVERLAYS draws none, not even
# a preset's linked overlay.
NO_OVERLAYS = "no_overlays"


def without_overlays(options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Render options with every overlay taken off (collection posters)."""
    out = dict(options or {})
    out["overlay_config_ids"] = []
    out["overlay_config_ids_below"] = []
    out.pop("overlay_config_id", None)
    out[NO_OVERLAYS] = True
    return out


def overlay_metadata(options: Dict[str, Any]) -> Dict[str, Any]:
    """The render options' overlay metadata, plus the season number when the
    poster is a season's (render options carry it as season_number)."""
    meta = dict(options.get("metadata") or {})
    season = options.get("season_number")
    if meta.get("season_number") in (None, "") and season not in (None, ""):
        meta["season_number"] = season
    return meta


def _season_of(ctx: Dict[str, Any]) -> Optional[int]:
    try:
        return int(ctx.get("season_number")) if ctx.get("season_number") not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _fill_seerr(ctx: Dict[str, Any], notes: Dict[str, str]) -> None:
    """Requester values for the item, from the Seerr snapshot. Values already
    in ctx (the preview's example values) win."""
    if ctx.get("requested_by") not in (None, "", []):
        given = ctx["requested_by"]
        names = [str(n) for n in given] if isinstance(given, (list, tuple)) else [str(given)]
        ctx["requested_by"] = names
        ctx.setdefault("requested_by_all", ", ".join(names))
        ctx.setdefault("request_count", len(names))
        if ctx.get("days_since_request") in (None, "") and ctx.get("requested_date"):
            ctx["days_since_request"] = _days_since(ctx["requested_date"], ctx.get("today"))
        return
    from . import seerr_client as sc
    if not sc.is_configured():
        notes["requested_by"] = "Seerr not set up (Settings → Ratings & Lists)"
        return
    from . import seerr_data as sd
    try:
        sd.ensure_fresh()
        tmdb_id, tvdb_id, media_type = _item_ids(ctx)
        if tvdb_id in (None, "") and ctx.get("tvdb_id"):
            tvdb_id = ctx.get("tvdb_id")
        match = sd.lookup(tmdb_id, tvdb_id, media_type, season=_season_of(ctx))
    except Exception as e:
        notes["requested_by"] = f"Seerr lookup failed: {e}"
        return
    if not match:
        why = "no Seerr request for this title" if _season_of(ctx) is None else "no Seerr request for this season"
        err = sd.status().get("last_error")
        if err:
            why += f" (Seerr not reachable: {err})"
        notes["requested_by"] = why
        if _season_of(ctx) is not None and "Seerr not reachable" not in why:
            ctx["season_requested"] = "no"
        return
    # A list, so the rule matches any requester; {requested_by} shows the first.
    ctx["requested_by"] = list(match["all"])
    ctx["requested_by_all"] = ", ".join(match["all"])
    ctx["request_count"] = match["count"]
    if match.get("date"):
        ctx["requested_date"] = match["date"]
        ctx["days_since_request"] = _days_since(match["date"], ctx.get("today"))
    if match.get("approved_by"):
        ctx["approved_by"] = match["approved_by"]
    if match.get("status"):
        ctx["seerr_status"] = match["status"]
    ctx["requested_4k"] = "yes" if match.get("is_4k") else "no"
    if match.get("seasons"):
        ctx["requested_seasons"] = sd.format_seasons(match["seasons"])
        ctx["requested_season_count"] = len(match["seasons"])
    if _season_of(ctx) is not None:
        ctx["season_requested"] = "yes" if match.get("season_requested") else "no"
    if match.get("avatar"):
        ctx["_requester_avatar"] = match["avatar"]


def needed_data(elements: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Which lazily-loaded data the elements use: stored file paths, MDBList
    ratings (conditions or text variables), and list membership (conditions;
    MDBList, WeTrakr, SIMKL or Floppy, see list_sources.py)."""
    rating_fields = _rating_field_names()
    needs = {"paths": False, "ratings": False, "lists": [], "ids": False, "added": False, "status": False,
             "release": False, "rating_fields": [], "network": False, "content_ratings": [], "streaming": [],
             "maintainerr": False, "seerr": False, "media_server": False, "facts": [], "watched_by": [],
             "awards_season": []}
    from .item_facts import ALL_KEYS as _FACT_KEYS
    for element in elements:
        for cond in element.get("conditions") or []:
            if not isinstance(cond, dict):
                continue
            field = str(cond.get("field") or "").strip().lower()
            if field in ("filepath", "file_path", "filename"):
                needs["paths"] = True
            elif field == "media_server":
                needs["media_server"] = True
            elif field in rating_fields:
                needs["ratings"] = True
                if field not in needs["rating_fields"]:
                    needs["rating_fields"].append(field)
            elif field in ("tmdb_id", "tvdb_id"):
                needs["ids"] = True
            elif field in ("days_since_added", "added", "added_date"):
                needs["added"] = True
            elif field in ("release_date", "days_since_release"):
                needs["release"] = True
            elif field in ("show_status",) + NEXT_AIR_KEYS:
                needs["status"] = True
            elif field == "watched_by":
                from .watched_state import rule_names
                for value in rule_names(cond.get("value")):
                    if value not in needs["watched_by"]:
                        needs["watched_by"].append(value)
            elif field in ("hdr", "atmos"):
                needs["paths"] = True
                if field not in needs["facts"]:
                    needs["facts"].append(field)
            elif field in _FACT_KEYS:
                if field not in needs["facts"]:
                    needs["facts"].append(field)
            elif field in MAINTAINERR_TEXT_KEYS:
                # v2.1.0-beta.12: "leaving" and its siblings as rule fields too.
                needs["maintainerr"] = True
            elif field in SEERR_TEXT_KEYS:
                needs["seerr"] = True
            elif field == "network":
                needs["network"] = True
            elif field in _REGIONAL_FIELDS:
                bucket = needs["content_ratings" if field == "content_rating" else "streaming"]
                region = condition_region(cond)
                if region not in bucket:
                    bucket.append(region)
            elif field in _LIST_FIELDS:
                for value in (cond.get("value") if isinstance(cond.get("value"), list) else [cond.get("value")]):
                    if value and str(value) not in needs["lists"]:
                        needs["lists"].append(str(value))
            elif _awards_field(field):
                if field not in needs["awards_season"]:
                    needs["awards_season"].append(field)
        if _uses_seerr_avatar(element):
            needs["seerr"] = True
        source = str(element.get("image_source") or "")
        if source in ("network_logo", "streaming_network_logos"):
            needs["network"] = True
        if source in ("streaming_logo", "streaming_network_logos"):
            region = str(element.get("streaming_region") or "US").upper()
            if region not in needs["streaming"]:
                needs["streaming"].append(region)
        text = element.get("text")
        if text:
            names = {m.group(1) for m in _VAR_RE.finditer(str(text))}
            if names & rating_fields:
                needs["ratings"] = True
                for name in sorted(names & rating_fields):
                    if name not in needs["rating_fields"]:
                        needs["rating_fields"].append(name)
            if names & {"days_since_added", "added_date"}:
                needs["added"] = True
            if names & {"release_date", "days_since_release"}:
                needs["release"] = True
            if names & ({"show_status"} | set(NEXT_AIR_KEYS)):
                needs["status"] = True
            if names & MAINTAINERR_TEXT_KEYS:
                needs["maintainerr"] = True
            if names & SEERR_TEXT_KEYS:
                needs["seerr"] = True
            if names & {"hdr", "hdr_text", "atmos"}:
                needs["paths"] = True  # the file name, when the server doesn't say
            for name in sorted(names & _FACT_KEYS):
                if name not in needs["facts"]:
                    needs["facts"].append(name)
            for name in sorted(n for n in names if _awards_field(n)):
                if name not in needs["awards_season"]:
                    needs["awards_season"].append(name)
    return needs


# Fields whose value depends on a country: the content rating (certification)
# and the streaming services. A condition says which country in "region" (US by
# default); the context holds one value list per country as "<field>@<REGION>".
_REGIONAL_FIELDS = ("content_rating", "streaming")


def condition_region(cond: Dict[str, Any]) -> str:
    region = re.sub(r"[^A-Za-z]", "", str(cond.get("region") or "")).upper()[:2]
    return region or "US"


def regional_key(field: str, region: str) -> str:
    return f"{field}@{(region or 'US').upper()}"


_FACTS_REFRESH_DAYS = 30


def _tmdb_facts(media_type: str, tmdb_id: Any) -> Tuple[Dict[str, Any], str]:
    """TMDb certifications for every country and (shows) the networks, kept in the
    database for 30 days so overlay checks don't ask TMDb on every render.
    Returns ({"content_ratings": {"US": "PG-13", ...}, "networks": [...]}, why-missing)."""
    import json
    from . import database as db
    kind = "show" if media_type == "show" else "movie"
    key = str(tmdb_id)
    row = None
    try:
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS tmdb_item_facts (media_type TEXT NOT NULL, tmdb_id TEXT NOT NULL, "
                         "facts_json TEXT, fetched_at TEXT NOT NULL, PRIMARY KEY (media_type, tmdb_id))")
            row = conn.execute("SELECT facts_json, fetched_at FROM tmdb_item_facts WHERE media_type = ? AND tmdb_id = ?",
                               (kind, key)).fetchone()
    except Exception:
        row = None
    cached = None
    if row:
        try:
            cached = json.loads(row["facts_json"] or "{}")
        except ValueError:
            cached = None
        fetched = _parse_date(row["fetched_at"])
        if cached is not None and fetched and (_date.today() - fetched).days < _FACTS_REFRESH_DAYS:
            return cached, ""
    try:
        from . import tmdb_client
        facts: Dict[str, Any] = {"content_ratings": {}, "networks": []}
        if kind == "show":
            data = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}/content_ratings", {})
            for r in data.get("results") or []:
                country, rating = str(r.get("iso_3166_1") or "").upper(), str(r.get("rating") or "").strip()
                if country and rating:
                    facts["content_ratings"][country] = rating
            details = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}", {})  # get_tv_show_details() drops networks
            facts["networks"] = [str(n.get("name")).strip() for n in (details.get("networks") or [])
                                 if isinstance(n, dict) and n.get("name")]
        else:
            data = tmdb_client._cached_tmdb_get(f"/movie/{int(tmdb_id)}/release_dates", {})
            for r in data.get("results") or []:
                country = str(r.get("iso_3166_1") or "").upper()
                dates = [d for d in (r.get("release_dates") or []) if str(d.get("certification") or "").strip()]
                # Theatrical first, then limited, digital, physical, TV, premiere.
                order = {3: 0, 2: 1, 4: 2, 5: 3, 6: 4, 1: 5}
                dates.sort(key=lambda d: order.get(d.get("type"), 9))
                if country and dates:
                    facts["content_ratings"][country] = str(dates[0]["certification"]).strip()
    except Exception as e:
        if cached is not None:
            return cached, ""
        return {}, f"TMDb lookup failed: {e}"
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO tmdb_item_facts (media_type, tmdb_id, facts_json, fetched_at) "
                         "VALUES (?, ?, ?, ?)", (kind, key, json.dumps(facts), _date.today().isoformat()))
            conn.commit()
    except Exception:
        pass
    return facts, ""


def content_rating_values(rating: Optional[str], region: str) -> List[str]:
    """A certification as Kometa's lists spell it: the bare value ("12A") and
    Plex's country-prefixed form ("gb/12A")."""
    if not rating:
        return []
    out = [rating]
    if "/" not in rating:
        out.append(f"{(region or 'US').lower()}/{rating}")
    return out


# TMDb show status -> the words Kometa's tvdb_status filter uses (plus canceled,
# which TMDb distinguishes from ended).
# v2.1.1-beta.17: when a show's next episode airs (TMDb's next_episode_to_air).
NEXT_AIR_KEYS = ("next_air", "next_air_date", "days_to_next_air")


def next_air_fields(air_date: str, today: Any) -> Dict[str, Any]:
    """{next_air_date, days_to_next_air, next_air}: next_air is "today",
    "tomorrow", a weekday within a week ("Friday") or a date ("Jan 12")."""
    try:
        import datetime as _dt
        d = _dt.date.fromisoformat(str(air_date)[:10])
    except ValueError:
        return {}
    t = _parse_date(today) if today else None
    if t is None:
        import datetime as _dt
        t = _dt.date.today()
    days = (d - t).days
    if days < 0:
        return {}
    text = "today" if days == 0 else "tomorrow" if days == 1 else d.strftime("%A") if days < 7 else f"{d.strftime('%b')} {d.day}"
    return {"next_air_date": d.isoformat(), "days_to_next_air": days, "next_air": text}


_SHOW_STATUS = {
    "returning series": "continuing", "ended": "ended", "canceled": "canceled", "cancelled": "canceled",
    "in production": "upcoming", "planned": "upcoming", "pilot": "upcoming",
}


def _is_tv(ctx: Dict[str, Any]) -> bool:
    return str(ctx.get("media_type") or "").lower() in ("tv", "show", "tv-show")


def _item_ids(ctx: Dict[str, Any]) -> Tuple[Optional[Any], Optional[Any], str]:
    media_type = "show" if str(ctx.get("media_type") or "").lower() in ("tv", "show", "tv-show") else "movie"
    tmdb_id, tvdb_id = ctx.get("tmdb_id"), ctx.get("tvdb_id")
    if not tmdb_id and ctx.get("rating_key"):
        try:
            from . import database as db
            tmdb_id, tvdb_id = db.get_ids_for_rating_key(str(ctx["rating_key"]))
        except Exception:
            pass
    return tmdb_id, tvdb_id, media_type


_RATING_SOURCE_NAMES = {
    "imdb": "IMDb", "tmdb": "TMDb", "trakt": "Trakt", "tomatoes": "Rotten Tomatoes (critics)",
    "tomatoesaudience": "Rotten Tomatoes (audience)", "metacritic": "Metacritic",
    "metacriticuser": "Metacritic (users)", "letterboxd": "Letterboxd", "myanimelist": "MyAnimeList",
}


def media_server_values(server_id: Optional[str]) -> List[str]:
    """[server id, server type] for the "Media server" rule, so a rule can name
    one server ("jellyfin-abc") or every server of a type ("silo")."""
    if not server_id:
        return []
    sid = str(server_id)
    stype = None
    try:
        from . import database as db
        for srv in (db.get_ui_settings() or {}).get("mediaServers") or []:
            if isinstance(srv, dict) and srv.get("id") == sid:
                stype = srv.get("type")
                break
    except Exception:
        pass
    stype = stype or ("plex" if sid == "plex-1" else sid.split("-", 1)[0])
    return [sid, stype] if stype and stype != sid else [sid]


def overlay_elements_for_options(options: Optional[Dict[str, Any]], template_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every layer of the overlays render options use (above and below the
    logo, plus a preset's legacy single link), with each overlay's own
    show-when rules as an extra stand-in element."""
    opts = options or {}
    ids: List[str] = []
    for key in ("overlay_config_ids", "overlay_config_ids_below"):
        for cid in opts.get(key) or []:
            if cid and str(cid) not in ids:
                ids.append(str(cid))
    try:
        from . import database as db
        if template_id and opts.get("preset_id"):
            linked = (db.get_preset(template_id, opts["preset_id"]) or {}).get("overlay_config_id")
            if linked and str(linked) not in ids:
                ids.append(str(linked))
        elements: List[Dict[str, Any]] = []
        for cid in ids:
            cfg = db.get_overlay_config(cid) or {}
            elements += [e for e in cfg.get("elements") or [] if isinstance(e, dict)]
            if cfg.get("conditions"):
                elements.append({"conditions": cfg["conditions"]})
        return elements
    except Exception:
        return []


def _media_server_conditions(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [c for e in elements for c in (e.get("conditions") or [])
            if isinstance(c, dict) and str(c.get("field") or "").strip().lower() == "media_server"]


def options_use_media_server(options: Optional[Dict[str, Any]], template_id: Optional[str] = None) -> bool:
    """Whether any overlay these options use has a "Media server" rule. When
    not, one render is right for every server and nothing else is checked."""
    return bool(_media_server_conditions(overlay_elements_for_options(options, template_id)))


def media_server_outcome(elements: List[Dict[str, Any]], server_id: Optional[str]) -> Tuple[bool, ...]:
    """How every "Media server" rule comes out for one server. Two servers with
    the same outcome get identical posters, so one render serves both."""
    ctx = {"media_server": media_server_values(server_id)}
    return tuple(check_condition(c, ctx) for c in _media_server_conditions(elements))


def _rating_source_name(field: str, sources: Dict[str, str]) -> str:
    """Which service a rating field reads from, for log notes."""
    if field in ("audience_rating", "critic_rating"):
        from . import server_ratings
        src = sources.get(field, "")
        src = server_ratings.mdblist_fallback_source(field, src) or src
        return _RATING_SOURCE_NAMES.get(src, src or field)
    if field == "mdb_rating":
        return "MDBList score"
    if field == "mdb_average_rating":
        return "MDBList average"
    if field.startswith("mdb_") and field.endswith("_rating"):
        src = field[4:-7]
        return _RATING_SOURCE_NAMES.get(src, src)
    return field


def _awards_field(name: str) -> bool:
    """An awards season field such as oscars_up_for (v2.1.1)."""
    try:
        from .awards_season import is_field
        return is_field(name)
    except Exception:
        return False


def build_context(meta: Dict[str, Any], needs_paths: bool = False,
                  elements: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Data context for conditions and text variables. Starts from the overlay
    metadata and adds derived fields. File paths, MDBList ratings and MDBList
    list membership are loaded only when the given elements use them (cached,
    so a render normally makes no API call)."""
    needs = needed_data(elements) if elements else {"paths": False, "ratings": False, "lists": []}
    needs.setdefault("added", False)
    needs.setdefault("status", False)
    needs.setdefault("release", False)
    needs.setdefault("network", False)
    needs.setdefault("content_ratings", [])
    needs.setdefault("streaming", [])
    needs.setdefault("maintainerr", False)
    needs.setdefault("seerr", False)
    needs.setdefault("media_server", False)
    needs.setdefault("facts", [])
    needs.setdefault("watched_by", [])
    needs.setdefault("awards_season", [])
    needs_paths = needs_paths or needs["paths"]
    ctx = dict(meta or {})
    # Why data a rule needs is missing (shown in the render log by data_summary()).
    notes: Dict[str, str] = {}
    ctx["_notes"] = notes
    ctx["resolution"] = normalize_resolution(ctx.get("video_resolution"))
    # v2.1.1-beta.15: the audio language as text ("EN"), for a {audio_language_text} pill.
    if ctx.get("audio_language") and not ctx.get("audio_language_text"):
        raw = str(ctx["audio_language"]).strip().lower().replace("_", "-").split("-", 1)[0]
        ctx["audio_language_text"] = (_LANG3.get(raw, raw) if len(raw) == 3 else raw[:2] if len(raw) == 2 else raw).upper()
    # "Poster" rule: a show's series poster or one of its season posters.
    if ctx.get("poster_level") in (None, ""):
        is_show = str(ctx.get("media_type") or "").lower() in ("tv", "show", "tv-show", "season")
        ctx["poster_level"] = "season" if _season_of(ctx) is not None else ("series" if is_show else "movie")
    # Today's date (the server's local time zone), for seasonal rules.
    # The preview may pass its own to test a season.
    if not _parse_date(ctx.get("today")):
        ctx["today"] = _date.today().isoformat()
    if ctx.get("year") is None and ctx.get("movie_year") not in (None, ""):
        ctx["year"] = ctx.get("movie_year")
    if ctx.get("title") is None and ctx.get("movie_title"):
        ctx["title"] = ctx.get("movie_title")
    labels = ctx.get("labels") or []
    ctx["labels"] = [str(label) for label in labels]
    # Media server the poster is for: set by whoever renders for a particular
    # server, else the item's own server (looked up only when a rule uses it).
    target = ctx.get("media_server")
    if isinstance(target, str) and target:
        ctx["media_server"] = media_server_values(target)
    elif needs["media_server"] and not target and ctx.get("rating_key"):
        try:
            from . import database as db
            ctx["media_server"] = media_server_values(db.get_server_id_for_rating_key(str(ctx["rating_key"])) or "plex-1")
        except Exception:
            ctx["media_server"] = []
    if needs_paths and "file_paths" not in ctx:
        paths: List[str] = []
        rating_key = ctx.get("rating_key")
        if rating_key:
            try:
                from . import database as db
                paths = db.get_file_paths(str(rating_key))
            except Exception:
                paths = []
        ctx["file_paths"] = paths
        if not paths:
            notes["filepath"] = "no file path stored yet, scan the library"
    if needs.get("ids") and (ctx.get("tmdb_id") in (None, "") or ctx.get("tvdb_id") in (None, "")) and ctx.get("rating_key"):
        try:
            from . import database as db
            cached_tmdb, cached_tvdb = db.get_ids_for_rating_key(str(ctx["rating_key"]))
            if ctx.get("tmdb_id") in (None, "") and cached_tmdb:
                ctx["tmdb_id"] = cached_tmdb
            if ctx.get("tvdb_id") in (None, "") and cached_tvdb:
                ctx["tvdb_id"] = cached_tvdb
        except Exception:
            pass
    if needs["added"] and (ctx.get("days_since_added") in (None, "") or ctx.get("added_date") in (None, "")):
        added_at = ctx.get("added_at") or ctx.get("addedAt")
        if not added_at and ctx.get("rating_key"):
            try:
                from . import database as db
                added_at = db.get_added_at_for_rating_key(str(ctx["rating_key"]))
            except Exception:
                added_at = None
        try:
            if added_at:
                import time
                if ctx.get("days_since_added") in (None, ""):
                    ctx["days_since_added"] = max(0, int((time.time() - float(added_at)) // 86400))
                if ctx.get("added_date") in (None, ""):
                    ctx["added_date"] = _datetime.fromtimestamp(float(added_at)).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            pass
        if ctx.get("days_since_added") in (None, ""):
            notes["days_since_added"] = "no date added stored yet, scan the library"
        if ctx.get("added_date") in (None, ""):
            notes["added_date"] = "no date added stored yet, scan the library"
    if needs["maintainerr"]:
        _fill_maintainerr(ctx, notes)
    if needs["seerr"]:
        _fill_seerr(ctx, notes)
    if needs["release"] and ctx.get("release_date") in (None, ""):
        tmdb_id, _tvdb, media_type = _item_ids(ctx)
        if not tmdb_id:
            notes["release_date"] = "this item has no TMDb ID"
        else:
            released, why = _release_date(media_type, tmdb_id)
            if released:
                ctx["release_date"] = released
            else:
                notes["release_date"] = why
    if needs["release"] and ctx.get("days_since_release") in (None, ""):
        rd = _parse_date(ctx.get("release_date"))
        if rd:
            # Negative before release: "is below 0" = not out yet.
            ctx["days_since_release"] = (_parse_date(ctx["today"]) - rd).days
        else:
            notes.setdefault("days_since_release", notes.get("release_date") or "no release date")
    if needs["status"] and ctx.get("show_status") in (None, ""):
        if not _is_tv(ctx):
            notes["show_status"] = "only TV shows have a status"
        else:
            tmdb_id, _tvdb, _mt = _item_ids(ctx)
            if not tmdb_id:
                notes["show_status"] = "this show has no TMDb ID"
            else:
                try:
                    from .tmdb_client import get_tv_show_details
                    details = get_tv_show_details(int(tmdb_id))
                    raw = str(details.get("status") or "").strip().lower()
                    for k, v in next_air_fields(details.get("next_episode_air_date") or "", ctx.get("today")).items():
                        ctx.setdefault(k, v)
                    if raw:
                        ctx["show_status"] = _SHOW_STATUS.get(raw, raw)
                    else:
                        notes["show_status"] = "TMDb has no status for this show"
                except Exception as e:
                    notes["show_status"] = f"TMDb lookup failed: {e}"
    if needs["network"] or needs["content_ratings"]:
        tmdb_id, _tvdb, media_type = _item_ids(ctx)
        facts, why = _tmdb_facts(media_type, tmdb_id) if tmdb_id else ({}, "this item has no TMDb ID")
        if needs["network"] and ctx.get("network") in (None, "", []):
            if media_type != "show":
                notes["network"] = "only TV shows have a network"
            elif facts.get("networks"):
                ctx["network"] = list(facts["networks"])
            else:
                notes["network"] = why or "TMDb lists no network for this show"
        for region in needs["content_ratings"]:
            key = regional_key("content_rating", region)
            if ctx.get(key) in (None, "", []):
                rating = (facts.get("content_ratings") or {}).get(region)
                if rating:
                    ctx[key] = content_rating_values(rating, region)
                else:
                    notes[key] = why or f"TMDb has no {region} content rating for it"
    if needs["streaming"]:
        tmdb_id, _tvdb, media_type = _item_ids(ctx)
        for region in needs["streaming"]:
            key = regional_key("streaming", region)
            if ctx.get(key) not in (None, "", []):
                continue
            if not tmdb_id:
                notes[key] = "this item has no TMDb ID"
                continue
            try:
                from .tmdb_client import get_watch_providers
                providers = get_watch_providers(int(tmdb_id), "tv" if media_type == "show" else "movie", region)
            except Exception as e:
                providers = []
                notes[key] = f"TMDb lookup failed: {e}"
            values: List[str] = []
            for prov in providers or []:
                if prov.get("provider_id") is not None:
                    values.append(str(prov["provider_id"]))
                if prov.get("provider_name"):
                    values.append(str(prov["provider_name"]))
            ctx[key] = values
            if not values:
                notes.setdefault(key, f"TMDb lists no {region} streaming service for it")
    if needs["ratings"]:
        tmdb_id, tvdb_id, media_type = _item_ids(ctx)
        try:
            from . import mdblist_client as mdb
            from . import server_ratings
            # Audience/critic rating from the media server when that's the
            # chosen source (or MDBList can't be used); MDBList for the rest.
            used = server_ratings.fill(ctx, media_type, tmdb_id, mdb.has_key())
            if used:
                ctx["_rating_sources"] = used
            wanted = set(needs.get("rating_fields") or [])
            still_needed = {f for f in wanted if ctx.get(f) in (None, "")}
            if wanted and not still_needed:
                pass  # everything came from the media server
            elif not mdb.has_key():
                if still_needed & {"audience_rating", "critic_rating"}:
                    notes["ratings"] = ("no rating for this item from the media server or TMDb (TMDb has no critic "
                                        "score), and no MDBList API key")
                else:
                    notes["ratings"] = "no MDBList API key in Settings > Ratings & Lists"
            else:
                if not tmdb_id and not tvdb_id:
                    notes["ratings"] = "this item has no TMDb/TVDB ID"
                data = mdb.get_ratings(media_type, tmdb_id=tmdb_id, tvdb_id=tvdb_id) if (tmdb_id or tvdb_id) else None
                fields = mdb.rating_fields(data or {})
                sources = server_ratings._sources()
                for key, value in fields.items():
                    if ctx.get(key) in (None, ""):  # values from the media server win
                        ctx[key] = value
                        if server_ratings.mdblist_fallback_source(key, sources.get(key, "")):
                            used[key] = server_ratings.fallback_label(key)
                # A media-server source neither the server nor MDBList had: TMDb.
                used.update(server_ratings.fill_after_mdblist(ctx, media_type, tmdb_id))
                if used:
                    ctx["_rating_sources"] = used
                if (tmdb_id or tvdb_id) and not fields and not used:
                    notes["ratings"] = "MDBList has no ratings for this item"
                elif fields:
                    missing = [f for f in wanted if ctx.get(f) in (None, "")]
                    if missing:
                        names = sorted({_rating_source_name(f, sources) for f in missing})
                        notes["ratings"] = f"MDBList has no {' or '.join(names)} score for this item"
        except Exception as e:  # never fail a render over ratings
            from .config import logger
            logger.debug("[OVERLAY] MDBList lookup failed: %s", e)
            notes.setdefault("ratings", f"MDBList lookup failed: {e}")
    if needs["watched_by"]:
        try:
            from . import watched_state
            watched_state.fill(ctx, list(needs["watched_by"]), notes)
        except Exception as e:  # never fail a render over watched state
            notes.setdefault("watched_by", f"lookup failed: {e}")
    if needs["awards_season"]:
        try:
            from . import awards_season
            awards_season.fill(ctx, list(needs["awards_season"]), notes)
        except Exception as e:  # never fail a render over awards
            notes.setdefault("awards_season", f"lookup failed: {e}")
    if needs["facts"]:
        tmdb_id, _tvdb, media_type = _item_ids(ctx)
        try:
            from . import item_facts
            item_facts.fill(ctx, set(needs["facts"]), notes, media_type, tmdb_id)
        except Exception as e:  # never fail a render over item facts
            from .config import logger
            logger.debug("[OVERLAY] Item facts failed: %s", e)
            notes.setdefault("item_facts", f"lookup failed: {e}")
    if needs["lists"]:
        tmdb_id, tvdb_id, media_type = _item_ids(ctx)
        try:
            from . import list_sources
            if not tmdb_id:
                ctx["lists"] = []
                notes["lists"] = "this item has no TMDb ID"
            else:
                ctx["lists"] = list_sources.lists_containing(needs["lists"], media_type, tmdb_id)
                setup = list_sources.setup_notes(needs["lists"])
                if setup:
                    notes["lists"] = "; ".join(setup)
        except Exception as e:  # never fail a render over lists
            from .config import logger
            logger.debug("[OVERLAY] List lookup failed: %s", e)
            ctx.setdefault("lists", [])
            notes.setdefault("lists", f"list lookup failed: {e}")
    return ctx


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

_RELEASE_REFRESH_DAYS = 30


def _parse_date(value: Any) -> Optional[_date]:
    """A YYYY-MM-DD date (anything after the date, like a time, is ignored)."""
    if isinstance(value, _datetime):
        return value.date()
    if isinstance(value, _date):
        return value
    text = str(value or "").strip()[:10]
    try:
        return _date.fromisoformat(text) if len(text) == 10 else None
    except ValueError:
        return None


def _month_day(value: Any) -> Optional[Tuple[int, int]]:
    """A yearly date, MM-DD (e.g. 12-25)."""
    m = re.fullmatch(r"\s*(\d{1,2})-(\d{1,2})\s*", str(value or ""))
    if not m:
        return None
    month, day = int(m.group(1)), int(m.group(2))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return month, day


def countdown_days(target: Any, today: _date) -> Optional[int]:
    """Whole days from `today` to the {countdown} date: YYYY-MM-DD (fixed; None
    once it has passed) or MM-DD (yearly; after the day it counts to next
    year's). 0 on the day. A yearly 02-29 means 03-01 in other years."""
    text = str(target or "").strip()
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
        y, mo, dd = (int(x) for x in text.split("-"))
        when = _parse_date(f"{y:04d}-{mo:02d}-{dd:02d}")
        if not when or when < today:
            return None
        return (when - today).days
    md = _month_day(text)
    if not md:
        return None

    def in_year(year: int) -> Optional[_date]:
        try:
            return _date(year, md[0], md[1])
        except ValueError:
            return _date(year, 3, 1) if md == (2, 29) else None

    when = in_year(today.year)
    if when is None:
        return None
    if when < today:
        when = in_year(today.year + 1)
    return (when - today).days if when else None


def _range_bounds(target: Any) -> Optional[Tuple[str, str]]:
    """A 'between' value: [start, end], or 'start..end' / 'start~end'."""
    if isinstance(target, (list, tuple)):
        parts = [str(t).strip() for t in target]
    else:
        parts = [p.strip() for p in re.split(r"\.\.|~", str(target or ""))]
    parts = [p for p in parts if p]
    return (parts[0], parts[1]) if len(parts) == 2 else None


def date_in_range(value: Any, target: Any) -> Optional[bool]:
    """Is the date `value` within the range `target` (both ends included)?
    MM-DD ends make a yearly range that may wrap past New Year (12-20..01-05);
    YYYY-MM-DD ends make a fixed range. None when either can't be read."""
    when = _parse_date(value)
    bounds = _range_bounds(target)
    if not when or not bounds:
        return None
    start_md, end_md = _month_day(bounds[0]), _month_day(bounds[1])
    if start_md and end_md:
        md = (when.month, when.day)
        if start_md <= end_md:
            return start_md <= md <= end_md
        return md >= start_md or md <= end_md
    start, end = _parse_date(bounds[0]), _parse_date(bounds[1])
    if not start or not end:
        return None
    if start > end:
        start, end = end, start
    return start <= when <= end


def _release_date(media_type: str, tmdb_id: Any) -> Tuple[Optional[str], str]:
    """Release date (movie) or first air date (show) from TMDb, kept in the
    database so overlay checks don't ask TMDb on every render. Re-asked after
    30 days, or daily while TMDb has no date yet. Returns (date, why-missing)."""
    from . import database as db
    kind = "show" if media_type == "show" else "movie"
    key = str(tmdb_id)
    row = None
    try:
        with db.get_db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS release_dates (media_type TEXT NOT NULL, tmdb_id TEXT NOT NULL, "
                         "release_date TEXT, fetched_at TEXT NOT NULL, PRIMARY KEY (media_type, tmdb_id))")
            row = conn.execute("SELECT release_date, fetched_at FROM release_dates WHERE media_type = ? AND tmdb_id = ?",
                               (kind, key)).fetchone()
    except Exception:
        row = None
    if row:
        fetched = _parse_date(row["fetched_at"])
        age = (_date.today() - fetched).days if fetched else 999
        if row["release_date"] and age < _RELEASE_REFRESH_DAYS:
            return row["release_date"], ""
        if not row["release_date"] and age < 1:
            return None, "TMDb has no release date for it yet"
    try:
        from . import tmdb_client
        if kind == "show":
            released = str(tmdb_client.get_tv_show_details(int(tmdb_id)).get("first_air_date") or "")[:10]
        else:
            released = str(tmdb_client.get_movie_details(int(tmdb_id)).get("release_date") or "")[:10]
    except Exception as e:
        if row and row["release_date"]:
            return row["release_date"], ""
        return None, f"TMDb lookup failed: {e}"
    released = released if _parse_date(released) else None
    try:
        with db.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO release_dates (media_type, tmdb_id, release_date, fetched_at) "
                         "VALUES (?, ?, ?, ?)", (kind, key, released, _date.today().isoformat()))
            conn.commit()
    except Exception:
        pass
    return released, ("" if released else "TMDb has no release date for it yet")


# --------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------

_NUMERIC_OPS = {"gt", "gte", "lt", "lte"}


def _as_number(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _field_values(field: str, ctx: Dict[str, Any]) -> List[Any]:
    """Every value a field has for this item (most fields have one; filepath
    and label can have several)."""
    field = (field or "").strip().lower()
    if field in ("filepath", "file_path", "filename"):
        return list(ctx.get("file_paths") or [])
    if field in ("label", "labels"):
        return list(ctx.get("labels") or [])
    if field in _LIST_FIELDS:
        return list(ctx.get("lists") or [])
    value = ctx.get(field)
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def _condition_values(cond: Dict[str, Any], ctx: Dict[str, Any]) -> List[Any]:
    """The item's values for a condition's field (regional fields per its region)."""
    field = str(cond.get("field") or "").strip().lower()
    if field in _REGIONAL_FIELDS:
        raw = ctx.get(regional_key(field, condition_region(cond)))
        return list(raw) if isinstance(raw, (list, tuple)) else ([] if raw in (None, "") else [raw])
    return _field_values(field, ctx)


def check_condition(cond: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    """One condition. Unknown ops fail closed (the element doesn't render), so a
    typo never shows a badge on every poster."""
    op = str(cond.get("op") or "eq").strip().lower()
    target = cond.get("value")
    field = str(cond.get("field") or "").strip().lower()
    values = _condition_values(cond, ctx)
    if field == "watched_by" and ctx.get("watched_by") is None:
        # Unknown (not a title card, or the server couldn't say): never drawn,
        # so a lookup failure can't blur every card (v2.1.0 spoiler blur).
        return False
    if field == "watched_by" and op in ("eq", "is", "ne", "not"):
        # v2.1.0-beta.11: "EnglandPJ, PJ97" is one person with a name per
        # server; watched when any of the names has watched it.
        from .watched_state import rule_names
        seen = {str(v).strip().casefold() for v in values}
        hit = any(n.casefold() in seen for n in rule_names(target))
        return hit if op in ("eq", "is") else not hit
    if field == "resolution":
        target = normalize_resolution(target) if not isinstance(target, list) else [normalize_resolution(t) for t in target]
    if field in _LIST_FIELDS:
        from .list_sources import normalize_list_key
        target = [normalize_list_key(t) or t for t in target] if isinstance(target, list) else (normalize_list_key(target) or target)

    if op == "exists":
        return bool(values)
    if op == "not_exists":
        return not values

    if op in ("regex", "not_regex"):
        # A list of patterns matches when any of them does (Kometa filter lists).
        try:
            patterns = [re.compile(str(t or "")) for t in (target if isinstance(target, list) else [target])]
        except re.error:
            return False
        hit = any(p.search(str(v)) for p in patterns for v in values)
        return hit if op == "regex" else not hit

    if op in ("between", "not_between"):
        hits = [date_in_range(v, target) for v in values]
        if not any(h is not None for h in hits):
            return False
        hit = any(h for h in hits)
        return hit if op == "between" else not hit

    if op in _NUMERIC_OPS and _parse_date(target):
        # Dates: gt = after, lt = before.
        when = next((d for d in (_parse_date(v) for v in values) if d), None)
        if not when:
            return False
        limit = _parse_date(target)
        return {"gt": when > limit, "gte": when >= limit, "lt": when < limit, "lte": when <= limit}[op]

    if op in _NUMERIC_OPS:
        threshold = _as_number(target)
        nums = [n for n in (_as_number(v) for v in values) if n is not None]
        if threshold is None or not nums:
            return False
        n = nums[0]
        return {"gt": n > threshold, "gte": n >= threshold, "lt": n < threshold, "lte": n <= threshold}[op]

    lowered = [str(v).strip().lower() for v in values]
    if op in ("in", "not_in"):
        if isinstance(target, (list, tuple)):
            options = list(target)
        else:
            options = str(target or "").split(",")  # "a, b" is a list too
        wanted = {str(t).strip().lower() for t in options if t is not None}
        hit = any(v in wanted for v in lowered)
        return hit if op == "in" else not hit
    if op in ("eq", "is", "contains"):
        want = str(target).strip().lower() if target is not None else ""
        return want in lowered if op != "contains" else any(want in v for v in lowered)
    if op in ("ne", "not", "not_contains"):
        want = str(target).strip().lower() if target is not None else ""
        return want not in lowered if op != "not_contains" else not any(want in v for v in lowered)
    return False


def conditions_pass(element: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    for cond in element.get("conditions") or []:
        if isinstance(cond, dict) and not check_condition(cond, ctx):
            return False
    return True


def _labels_pass(element: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    """The existing show_if_label/hide_if_label rule (case-insensitive)."""
    labels_lower = [label.lower() for label in ctx.get("labels") or []]
    show = element.get("show_if_label")
    hide = element.get("hide_if_label")
    if show and str(show).lower() not in labels_lower:
        return False
    if hide and str(hide).lower() in labels_lower:
        return False
    return True


def needs_file_paths(elements: List[Dict[str, Any]]) -> bool:
    for element in elements:
        for cond in element.get("conditions") or []:
            if isinstance(cond, dict) and str(cond.get("field") or "").lower() in ("filepath", "file_path", "filename"):
                return True
    return False


def select_elements(elements: List[Dict[str, Any]], ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Which elements render for this item, in their original order.

    1. label rules and conditions
    2. group/weight: highest weight per group wins (ties keep the first)
    3. suppress: a rendering element removes the named elements
    """
    passing = [e for e in elements if _labels_pass(e, ctx) and conditions_pass(e, ctx)]

    winners: Dict[str, Tuple[float, int]] = {}
    for idx, element in enumerate(passing):
        group = element.get("group")
        if not group:
            continue
        weight = _as_number(element.get("weight")) or 0.0
        best = winners.get(group)
        if best is None or weight > best[0]:
            winners[group] = (weight, idx)
    kept = [
        e for idx, e in enumerate(passing)
        if not e.get("group") or winners.get(e["group"], (None, idx))[1] == idx
    ]

    suppressed = set()
    for element in kept:
        for name in element.get("suppress") or []:
            suppressed.add(str(name))
    if suppressed:
        kept = [e for e in kept if str(e.get("name") or "") not in suppressed]
    return kept


# --------------------------------------------------------------------------
# Text variables
# --------------------------------------------------------------------------

def _format_value(value: Any, fmt: str = "") -> str:
    """fmt is Kometa's text modifier (modules/overlays.py): "%" = value x 10 as a
    whole number (7.6 -> 76), "#" = one decimal without a trailing ".0", "/" = half,
    one decimal. Non-numbers ignore it."""
    if fmt:
        try:
            num = float(value)
        except (TypeError, ValueError):
            return str(value)
        if fmt == "%":
            return str(int(num * 10))
        if fmt == "#":
            text = f"{num:.1f}"
            return text[:-2] if text.endswith(".0") else text
        if fmt == "/":
            return f"{num / 2:.1f}"
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def fill_text(template: str, ctx: Dict[str, Any], element: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Replace {variable} placeholders. Returns None when a referenced variable
    is missing or blank, so the element is skipped rather than drawing an empty
    pill (Kometa's ignore_blank_results). {countdown} comes from the layer's own
    `countdown_to` date, so it needs `element`."""
    missing = False

    def repl(match: "re.Match[str]") -> str:
        nonlocal missing
        key = match.group(1)
        if key in ("title", "movie_title"):
            value = ctx.get("movie_title") or ctx.get("title")
        elif key in ("year", "movie_year"):
            value = ctx.get("movie_year") or ctx.get("year")
        elif key == "countdown":
            value = None
            if element is not None:
                value = countdown_days(element.get("countdown_to"), _parse_date(ctx.get("today")) or _date.today())
        elif key == "seerr_status":
            from .seerr_data import STATUS_LABELS
            raw = ctx.get(key)
            value = STATUS_LABELS.get(str(raw), raw) if raw not in (None, "") else None
        elif key == "requested_by":
            # A list (every requester, for rules); the text shows the first.
            value = ctx.get(key)
            if isinstance(value, (list, tuple)):
                value = value[0] if value else None
        else:
            value = ctx.get(key)
        if value is None or str(value).strip() == "":
            missing = True
            return ""
        return _format_value(value, match.group(2))

    out = _VAR_RE.sub(repl, template or "")
    return None if missing else out


# --------------------------------------------------------------------------
# Kometa placement
# --------------------------------------------------------------------------

def _offset_px(value: Any, span: int, kometa_span: int) -> int:
    """Kometa offset (int pixels in 1000x1500 space, or "10%") -> canvas pixels."""
    if value is None:
        return 0
    text = str(value).strip()
    if text.endswith("%"):
        pct = _as_number(text[:-1]) or 0.0
        return int(round(span * pct / 100.0))
    num = _as_number(text) or 0.0
    return int(round(num * span / kometa_span))


def place_box(element: Dict[str, Any], W: int, H: int, bw: int, bh: int) -> Tuple[int, int]:
    """Top-left corner of a bw x bh box placed with Kometa's align + offset."""
    h_align = str(element.get("horizontal_align") or "left").lower()
    v_align = str(element.get("vertical_align") or "top").lower()
    hx = _offset_px(element.get("horizontal_offset"), W, KOMETA_W)
    vy = _offset_px(element.get("vertical_offset"), H, KOMETA_H)
    if h_align == "right":
        x = W - bw - hx
    elif h_align == "center":
        x = (W - bw) // 2 + hx
    else:
        x = hx
    if v_align == "bottom":
        y = H - bh - vy
    elif v_align == "center":
        y = (H - bh) // 2 + vy
    else:
        y = vy
    return x, y


def _scale(W: int, H: int) -> float:
    """Size multiplier from Kometa's 1000x1500 canvas (2.0 for 2000x3000)."""
    return min(W / KOMETA_W, H / KOMETA_H)


def _parse_color(value: Any, default: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    """#RGB, #RRGGBB or #RRGGBBAA."""
    if not value:
        return default
    text = str(value).strip().lstrip("#")
    try:
        if len(text) == 3:
            r, g, b = (int(c * 2, 16) for c in text)
            return (r, g, b, 255)
        if len(text) == 6:
            return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16), 255)
        if len(text) == 8:
            return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16), int(text[6:8], 16))
    except ValueError:
        pass
    return default


def _load_element_font(element: Dict[str, Any], size: int):
    """A font file stored with the overlay assets (font_path, relative to the
    config dir), else the app's normal font lookup by family."""
    font_path = element.get("font_path")
    if font_path:
        try:
            from .config import settings
            path = Path(font_path)
            if not path.is_absolute():
                path = Path(settings.CONFIG_DIR) / path
            if path.exists():
                return _apply_font_style(ImageFont.truetype(str(path), size), element.get("font_style"))
        except Exception:
            pass
    from .templates.universal import _load_font
    weight = str(element.get("font_weight") or "700")
    return _apply_font_style(_load_font(element.get("font_family") or "arial", size, weight), element.get("font_style"))


def _apply_font_style(font, style: Any):
    """Pick a named style of a variable font (Kometa's font_style). A font with
    no such style, or no styles at all, is used as it is."""
    if not style or font is None:
        return font
    try:
        wanted = str(style).strip().lower()
        for name in font.get_variation_names():
            label = name.decode("utf-8", "ignore") if isinstance(name, bytes) else str(name)
            if label.strip().lower() == wanted:
                font.set_variation_by_name(name)
                break
    except Exception:
        pass  # not a variable font (or no FreeType variation support)
    return font


def _load_seerr_avatar(element: Dict[str, Any], ctx: Optional[Dict[str, Any]]) -> Optional[Image.Image]:
    """The first requester's avatar (square, round unless avatar_round is off)."""
    avatar = (ctx or {}).get("_requester_avatar")
    if not avatar:
        return None
    try:
        from . import seerr_client
        return seerr_client.load_avatar(str(avatar), round_=element.get("avatar_round") is not False)
    except Exception:
        return None


def _first_name(value: Any, skip_ids: bool = False) -> Optional[str]:
    for v in (value if isinstance(value, list) else [value]):
        v = str(v or "").strip()
        if v and not (skip_ids and v.isdigit()):
            return v
    return None


TMDB_LOGO_BASE = "https://image.tmdb.org/t/p/w500"


def tmdb_logo_url(logo_path: Any) -> str:
    """TMDb's picture of a logo_path, as a PNG (TMDb serves its SVG logos as PNG too)."""
    path = str(logo_path or "").strip()
    if not path.startswith("/") or "/" in path[1:] or ".." in path:
        return ""
    if path.lower().endswith(".svg"):
        path = path[:-4] + ".png"
    return TMDB_LOGO_BASE + path


def _streaming_logo_path(ctx: Dict[str, Any], region: str) -> str:
    """logo_path of the title's first streaming service in the region (TMDb, cached)."""
    tmdb_id, _tvdb, media_type = _item_ids(ctx)
    if not tmdb_id:
        return ""
    try:
        from .tmdb_client import get_watch_providers
        providers = get_watch_providers(int(tmdb_id), "tv" if media_type == "show" else "movie", region) or []
    except Exception:
        return ""
    first = next((p for p in providers if isinstance(p, dict) and p.get("logo_path")), None)
    return str(first["logo_path"]) if first else ""


def _network_logo_path(ctx: Dict[str, Any], name: str) -> str:
    """logo_path of the show's network called ``name`` (TMDb's show details, cached)."""
    tmdb_id, _tvdb, media_type = _item_ids(ctx)
    if not tmdb_id or media_type != "show":
        return ""
    try:
        from . import tmdb_client
        details = tmdb_client._cached_tmdb_get(f"/tv/{int(tmdb_id)}", {})
    except Exception:
        return ""
    nets = [n for n in (details.get("networks") or []) if isinstance(n, dict) and n.get("logo_path")]
    match = next((n for n in nets if str(n.get("name") or "").strip().lower() == name.strip().lower()), None)
    return str((match or (nets[0] if nets else {})).get("logo_path") or "")


def _by_name(kind: str, name: str, region: str) -> str:
    """With no title to ask (a preview's example values): TMDb's logo by name."""
    try:
        from . import tmdb_logos
        return tmdb_logos.network_logo_path(name) if kind == "network" else tmdb_logos.streaming_logo_path(name, region)
    except Exception:
        return ""


def title_logo_urls(element: Dict[str, Any], ctx: Optional[Dict[str, Any]]) -> List[str]:
    """TMDb's logo URLs the layer shows for the title: its streaming service,
    its network, or both (streaming first, once if the same logo). A service
    or network TMDb has no logo for is left out. A preview's made-up values
    (ctx "_logo_urls", by name) win."""
    source = str(element.get("image_source") or "")
    ctx = ctx or {}
    region = str(element.get("streaming_region") or "US").upper()
    given = ctx.get("_logo_urls") if isinstance(ctx.get("_logo_urls"), dict) else {}
    urls: List[str] = []
    if source in ("streaming_logo", "streaming_network_logos"):
        name = _first_name(ctx.get(regional_key("streaming", region)), skip_ids=True)
        if name:
            urls.append(given.get(name) or tmdb_logo_url(_streaming_logo_path(ctx, region)
                                                         or _by_name("streaming", name, region)))
    if source in ("network_logo", "streaming_network_logos"):
        name = _first_name(ctx.get("network"))
        if name:
            urls.append(given.get(name) or tmdb_logo_url(_network_logo_path(ctx, name) or _by_name("network", name, region)))
    out: List[str] = []
    for u in urls:
        if u.startswith("http") and u not in out:
            out.append(u)
    return out


def title_logo_image(element: Dict[str, Any], ctx: Optional[Dict[str, Any]]) -> Optional[Image.Image]:
    """The layer's title logo(s) as one image in Kometa units, or None."""
    from .templates.universal import _fetch_url_badge_image
    logos = []
    for url in title_logo_urls(element, ctx):
        img = _fetch_url_badge_image(url)
        if img is not None:
            logos.append(_fit_logo(img.convert("RGBA"), element))
    if not logos:
        return None
    if len(logos) == 1:
        out = logos[0]
    else:
        gap = int(_as_number(element.get("logo_gap")) or 40)
        w = sum(i.width for i in logos) + gap * (len(logos) - 1)
        h = max(i.height for i in logos)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        x = 0
        for i in logos:
            out.alpha_composite(i, (x, (h - i.height) // 2))
            x += i.width + gap
        out.info["logo_lum"] = min(i.info.get("logo_lum", 1.0) for i in logos)
    if element.get("logo_shadow"):
        out = _with_shadow(out)
    return out


def _with_shadow(img: Image.Image) -> Image.Image:
    """A soft dark shadow under the logos, so they read on a light poster."""
    from PIL import ImageFilter
    pad = 14
    base = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    alpha = Image.new("L", base.size, 0)
    alpha.paste(img.getchannel("A"), (pad, pad))
    alpha = alpha.filter(ImageFilter.GaussianBlur(7)).point(lambda a: int(a * 0.75))
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 255))
    shadow.putalpha(alpha)
    base.alpha_composite(shadow, (0, 3))
    base.alpha_composite(img, (pad, pad))
    base.info.update(img.info)
    return base


LOGO_BOX = (190, 64)   # default logo size in Kometa units (width, height)
LIGHT_BACK = "#F1F3F7EB"


def _fit_logo(img: Image.Image, element: Dict[str, Any]) -> Image.Image:
    """A title logo cropped to what it draws and fitted into logo_width x
    logo_height (Kometa units), with its brightness in info["logo_lum"] so an
    "auto" back box can pick a light box for a dark logo."""
    box = img.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if box:
        img = img.crop(box)
    bw = _as_number(element.get("logo_width")) or LOGO_BOX[0]
    bh = _as_number(element.get("logo_height")) or LOGO_BOX[1]
    k = min(bw / max(1, img.width), bh / max(1, img.height))
    img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
    small = img.resize((max(1, img.width // 4), max(1, img.height // 4)))
    total = n = 0.0
    for r, g, b, a in small.getdata():
        if a > 128:
            total += 0.2126 * (r / 255) ** 2.2 + 0.7152 * (g / 255) ** 2.2 + 0.0722 * (b / 255) ** 2.2
            n += 1
    img.info["logo_lum"] = total / n if n else 1.0
    return img


def _load_element_image(element: Dict[str, Any], ctx: Optional[Dict[str, Any]] = None) -> Optional[Image.Image]:
    from .config import settings
    if _uses_seerr_avatar(element):
        return _load_seerr_avatar(element, ctx)
    if str(element.get("image_source") or "") in LOGO_SOURCES:
        return title_logo_image(element, ctx)
    asset_id = element.get("asset_id")
    if asset_id:
        try:
            from . import database as db
            asset = db.get_overlay_asset(asset_id)
            if asset:
                path = Path(settings.CONFIG_DIR) / asset["file_path"]
                if path.exists():
                    return Image.open(path).convert("RGBA")
        except Exception:
            return None
    url = element.get("url")
    if url:
        from .templates.universal import _fetch_url_badge_image
        img = _fetch_url_badge_image(str(url))
        return img.convert("RGBA") if img is not None else None
    return None


def _render_content(element: Dict[str, Any], ctx: Dict[str, Any], s: float) -> Optional[Image.Image]:
    """The element's content as a transparent RGBA image, sized for the canvas."""
    text_template = element.get("text")
    if text_template:
        text = fill_text(str(text_template), ctx, element)
        if not text:
            return None
        size = max(1, int(round((_as_number(element.get("font_size")) or 40) * s)))
        font = _load_element_font(element, size)
        stroke = int(round((_as_number(element.get("stroke_width")) or 0) * s))
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        left, top, right, bottom = probe.textbbox((0, 0), text, font=font, stroke_width=stroke)
        img = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)), (0, 0, 0, 0))
        ImageDraw.Draw(img).text(
            (-left, -top), text, font=font,
            fill=_parse_color(element.get("font_color"), (255, 255, 255, 255)),
            stroke_width=stroke,
            stroke_fill=_parse_color(element.get("stroke_color"), (0, 0, 0, 255)),
        )
        addon = _load_addon_image(element, s, ctx)
        if addon is None and str(element.get("image_source") or "") in LOGO_SOURCES:
            return None  # "Streaming on" with no logo to show: skip the layer
        if addon is None:
            return img
        out = _with_addon(img, addon, element, s)
        if "logo_lum" in addon.info:
            out.info["logo_lum"] = addon.info["logo_lum"]
        return out

    img = _load_element_image(element, ctx)
    if img is None:
        return None
    lum = img.info.get("logo_lum")
    mult = (_as_number(element.get("scale")) or 1.0) * s
    if abs(mult - 1.0) > 1e-6:
        img = img.resize((max(1, int(img.width * mult)), max(1, int(img.height * mult))), Image.LANCZOS)
    if lum is not None:
        img.info["logo_lum"] = lum
    return img


def _load_addon_image(element: Dict[str, Any], s: float, ctx: Optional[Dict[str, Any]] = None) -> Optional[Image.Image]:
    """The image drawn next to a text layer (Kometa's text addon), sized for the canvas."""
    if not (element.get("asset_id") or element.get("url") or _uses_seerr_avatar(element)
            or str(element.get("image_source") or "") in LOGO_SOURCES):
        return None
    img = _load_element_image(element, ctx)
    if img is None:
        return None
    lum = img.info.get("logo_lum")
    mult = (_as_number(element.get("addon_scale")) or 1.0) * s
    if abs(mult - 1.0) > 1e-6:
        img = img.resize((max(1, int(img.width * mult)), max(1, int(img.height * mult))), Image.LANCZOS)
    if lum is not None:
        img.info["logo_lum"] = lum
    return img


def _addon_cross(total: int, size: int, align: str) -> int:
    """Offset of one item across the layout's other axis."""
    if align == "start":
        return 0
    if align == "end":
        return total - size
    return (total - size) // 2


def _with_addon(text_img: Image.Image, addon: Image.Image, element: Dict[str, Any], s: float) -> Image.Image:
    """Text and its addon image in one box, laid out like Kometa's get_backdrop:
    left/right put them side by side, top/bottom stack them. Across the other
    axis the smaller one is centered (Kometa), or put at the start/end with
    addon_align."""
    off = int(round((_as_number(element.get("addon_offset")) or 0) * s))
    pos = str(element.get("addon_position") or "left").lower()
    align = str(element.get("addon_align") or "center").lower()
    tw, th = text_img.size
    iw, ih = addon.size
    if pos in ("left", "right"):
        bw, bh = tw + iw + off, max(th, ih)
        ty, ay = _addon_cross(bh, th, align), _addon_cross(bh, ih, align)
        if pos == "left":
            tx, ax = iw + off, 0
        else:
            tx, ax = 0, tw + off
    else:
        bw, bh = max(tw, iw), th + ih + off
        tx, ax = _addon_cross(bw, tw, align), _addon_cross(bw, iw, align)
        if pos == "top":
            ty, ay = ih + off, 0
        else:
            ty, ay = 0, th + off
    out = Image.new("RGBA", (max(1, bw), max(1, bh)), (0, 0, 0, 0))
    out.alpha_composite(addon, (ax, ay))
    out.alpha_composite(text_img, (tx, ty))
    return out


def blur_radius(elements: List[Dict[str, Any]], W: int, H: int) -> float:
    """The blur to apply for these selected layers: the largest one (Kometa uses
    the strongest blur(N) only), scaled from Kometa's 1000x1500 canvas."""
    amounts = [_as_number(e.get("blur_amount")) or 0 for e in elements if e.get("type") == "blur"]
    amount = max([a for a in amounts if a > 0], default=0)
    return amount * _scale(W, H) if amount else 0.0


def apply_blur(canvas: Image.Image, radius: float) -> Image.Image:
    if radius <= 0:
        return canvas
    from PIL import ImageFilter
    return canvas.filter(ImageFilter.GaussianBlur(radius))


STACK_DIRECTIONS = ("down", "up", "right", "left")


def stack_layout(stack: Dict[str, Any], sizes: List[Optional[Tuple[int, int]]], W: int, H: int
                 ) -> List[Optional[Tuple[int, int]]]:
    """v2.1.2: where a stack's boxes go. The first box sits at the stack's
    corner (align + offsets, like any Kometa layer); each next one follows the
    one before it in the stack's direction, with the gap between them, and
    lines up with the corner on the other axis. A None size (a layer that
    isn't drawn) takes no room. Same as stackLayout() in overlayEngine.ts."""
    direction = str(stack.get("direction") or "down").lower()
    if direction not in STACK_DIRECTIONS:
        direction = "down"
    vertical = direction in ("down", "up")
    gap = _offset_px(stack.get("gap") or 0, H if vertical else W, KOMETA_H if vertical else KOMETA_W)
    out: List[Optional[Tuple[int, int]]] = []
    prev: Optional[Tuple[int, int, int, int]] = None
    for size in sizes:
        if size is None:
            out.append(None)
            continue
        bw, bh = size
        x, y = place_box(stack, W, H, bw, bh)
        if prev is not None:
            px, py, pw, ph = prev
            if direction == "down":
                y = py + ph + gap
            elif direction == "up":
                y = py - gap - bh
            elif direction == "right":
                x = px + pw + gap
            else:
                x = px - gap - bw
        out.append((x, y))
        prev = (x, y, bw, bh)
    return out


def _queue_members(selected: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Each queue's selected layers, highest weight first (then layer order)."""
    queues: Dict[str, List[Tuple[float, int, Dict[str, Any]]]] = {}
    for idx, element in enumerate(selected):
        name = element.get("queue")
        if name and (isinstance(element.get("queue_stack"), dict) or isinstance(element.get("queue_positions"), list)):
            queues.setdefault(str(name), []).append((_as_number(element.get("weight")) or 0.0, idx, element))
    out: Dict[str, List[Dict[str, Any]]] = {}
    for name, members in queues.items():
        members.sort(key=lambda m: (-m[0], m[1]))
        out[name] = [m[2] for m in members]
    return out


def queue_placements(selected: List[Dict[str, Any]], ctx: Optional[Dict[str, Any]] = None,
                     W: int = 0, H: int = 0) -> Dict[int, Optional[Dict[str, Any]]]:
    """Kometa queues: the selected layers of each queue, highest weight first,
    take the queue's positions in order. Returns {id(element): position} for
    queued layers; None means the queue ran out of positions (not drawn).

    v2.1.2: a queue with "queue_stack" (a stack) places its layers one after
    another from a corner instead (see stack_layout); that needs the item's
    values and the canvas size to measure each layer. The position then holds
    the box's top-left corner in canvas pixels ("_xy")."""
    out: Dict[int, Optional[Dict[str, Any]]] = {}
    for members in _queue_members(selected).values():
        stack = members[0].get("queue_stack") if isinstance(members[0].get("queue_stack"), dict) else None
        if stack is not None and ctx is not None and W and H:
            limit = _as_number(stack.get("max"))
            sizes: List[Optional[Tuple[int, int]]] = []
            boxes: List[Any] = []
            shown = 0
            for element in members:
                box = None
                if not limit or shown < limit:
                    try:
                        box = _kometa_box({**element, "placement": "kometa"}, ctx, W, H)
                    except Exception:
                        box = None
                    if box is not None:
                        shown += 1
                boxes.append(box)
                sizes.append((box[1], box[2]) if box is not None else None)
            for element, box, xy in zip(members, boxes, stack_layout(stack, sizes, W, H)):
                # The measured box goes with the position, so it's drawn with the same content.
                out[id(element)] = {"_xy": xy, "_box": box} if xy is not None else None
            continue
        for slot, element in enumerate(members):
            positions = element.get("queue_positions") or []
            pos = positions[slot] if slot < len(positions) and isinstance(positions[slot], dict) else None
            out[id(element)] = pos
    return out


def _kometa_box(element: Dict[str, Any], ctx: Dict[str, Any], W: int, H: int
                ) -> Optional[Tuple[Image.Image, int, int, int]]:
    """A Kometa-placed layer's content and its box size: (content, bw, bh, pad),
    or None when the layer has nothing to draw (a missing value, no logo)."""
    s = _scale(W, H)
    if element.get("box_only"):
        # Kometa's "backdrop" overlay: just the box. A missing size fills the canvas.
        content = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        element = dict(element)
        element.setdefault("back_width", KOMETA_W)
        element.setdefault("back_height", KOMETA_H)
    else:
        content = _render_content(element, ctx, s)
    if content is None:
        return None
    pad = int(round((_as_number(element.get("back_padding")) or 0) * s))
    back_w = _as_number(element.get("back_width"))
    back_h = _as_number(element.get("back_height"))
    bw = int(round(back_w * s)) if back_w else content.width + pad * 2
    bh = int(round(back_h * s)) if back_h else content.height + pad * 2
    return content, bw, bh, pad


def render_kometa_element(canvas: Image.Image, element: Dict[str, Any], ctx: Dict[str, Any]) -> Image.Image:
    """Draw one Kometa-placed element (back box + content) onto the canvas.
    A stacked layer (v2.1.2) comes with its box measured ("_box") and placed ("_xy")."""
    if canvas.mode != "RGBA":
        canvas = canvas.convert("RGBA")
    W, H = canvas.size
    s = _scale(W, H)

    box = element.get("_box") or _kometa_box(element, ctx, W, H)
    if box is None:
        return canvas
    content, bw, bh, pad = box
    if element.get("box_only"):
        element = dict(element)
        element.setdefault("back_width", KOMETA_W)
        element.setdefault("back_height", KOMETA_H)

    xy = element.get("_xy")
    x, y = (int(xy[0]), int(xy[1])) if xy else place_box(element, W, H, bw, bh)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))

    back_color = element.get("back_color")
    if isinstance(back_color, str) and back_color.lower().startswith("auto"):
        # "auto" or "auto:#dark": a light box behind a dark logo, else the dark one.
        dark = back_color.split(":", 1)[1] if ":" in back_color else "#10131BD9"
        lum = content.info.get("logo_lum")
        back_color = LIGHT_BACK if lum is not None and lum < 0.2 else dark
    line_w = int(round((_as_number(element.get("back_line_width")) or 0) * s))
    if back_color or (line_w and element.get("back_line_color")):
        radius = int(round((_as_number(element.get("back_radius")) or 0) * s))
        draw = ImageDraw.Draw(layer)
        draw.rounded_rectangle(
            [x, y, x + bw - 1, y + bh - 1],
            radius=radius,
            fill=_parse_color(back_color, (0, 0, 0, 0)) if back_color else None,
            outline=_parse_color(element.get("back_line_color"), (255, 255, 255, 255)) if line_w else None,
            width=line_w or 1,
        )

    # Content inside the box (Kometa's back_align); centered by default.
    align = str(element.get("back_align") or "center").lower()
    cx = x + (bw - content.width) // 2
    cy = y + (bh - content.height) // 2
    if "left" in align:
        cx = x + pad
    elif "right" in align:
        cx = x + bw - pad - content.width
    if "top" in align:
        cy = y + pad
    elif "bottom" in align:
        cy = y + bh - pad - content.height
    content_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    content_layer.paste(content, (cx, cy))  # clips at the canvas edge
    layer = Image.alpha_composite(layer, content_layer)
    return Image.alpha_composite(canvas, layer)


# --------------------------------------------------------------------------
# Plain-language explanations for the render log
# --------------------------------------------------------------------------

FIELD_LABELS = {
    "resolution": "Resolution", "video_resolution": "Resolution", "video_codec": "Video codec",
    "audio_codec": "Audio codec", "audio_channels": "Audio channels", "audio_language": "Audio language",
    "filepath": "File path", "file_path": "File path", "filename": "File path", "edition": "Edition",
    "label": "Label", "labels": "Label", "list": "List", "lists": "List", "mdblist_list": "MDBList list",
    "media_type": "Movie or show", "year": "Year", "title": "Title", "studio": "Studio",
    "streaming_platform": "Streaming platform", "tmdb_id": "TMDb ID", "tvdb_id": "TVDB ID",
    "audience_rating": "Audience rating", "critic_rating": "Critic rating", "mdb_rating": "MDBList score",
    "mdb_average_rating": "MDBList average", "mdb_imdb_rating": "IMDb rating", "mdb_tomatoes_rating": "Rotten Tomatoes",
    "mdb_tomatoesaudience_rating": "RT audience", "mdb_metacritic_rating": "Metacritic",
    "mdb_metacriticuser_rating": "Metacritic user score", "mdb_tmdb_rating": "TMDb rating",
    "mdb_trakt_rating": "Trakt rating", "mdb_letterboxd_rating": "Letterboxd rating",
    "mdb_myanimelist_rating": "MyAnimeList score",
    "days_since_added": "Days since added", "show_status": "Show status",
    "today": "Today's date", "added_date": "Date added", "release_date": "Release date",
    "days_since_release": "Days since release",
    "removal_date": "Removal date", "days_until_removal": "Days until removal",
    "maintainerr_collection": "Maintainerr collection",
    "requested_by": "Requested by", "request_count": "Number of requesters",
    "days_since_request": "Days since requested", "approved_by": "Approved by",
    "seerr_status": "Seerr status", "requested_4k": "Requested in 4K",
    "requested_season_count": "Number of requested seasons", "season_requested": "This season requested",
    "poster_level": "Poster",
    "content_rating": "Content rating", "network": "Network", "streaming": "Streaming service",
    "imdb_rating": "IMDb rating", "tmdb_rating": "TMDb rating", "rt_critic": "Rotten Tomatoes critic score",
    "rt_audience": "Rotten Tomatoes audience score", "rt_critic_state": "Fresh or rotten",
    "rt_audience_state": "Audience upright or spilled", "runtime": "Runtime", "aspect_ratio": "Aspect ratio",
    "subtitle_language": "Subtitle language", "subtitle_count": "Number of subtitle languages",
    "post_credits": "Post-credits scene", "oscar_wins": "Oscar wins", "oscar_nominations": "Oscar nominations",
    "emmy_wins": "Emmy wins", "emmy_nominations": "Emmy nominations", "golden_globe_wins": "Golden Globe wins",
    "award_wins": "Award wins", "award_nominations": "Award nominations", "watched_by": "Watched by",
}
_OP_WORDS = {
    "eq": "is", "is": "is", "ne": "is not", "not": "is not", "in": "is one of", "not_in": "is none of",
    "contains": "contains", "not_contains": "doesn't contain", "regex": "matches", "not_regex": "doesn't match",
    "gt": "is above", "gte": "is at least", "lt": "is below", "lte": "is at most",
    "exists": "is set", "not_exists": "is empty",
    "between": "is between", "not_between": "is not between",
}


def element_label(element: Dict[str, Any]) -> str:
    name = str(element.get("name") or "").strip()
    if name:
        return name
    etype = str(element.get("type") or "layer").replace("_", " ")
    text = str(element.get("text") or "").strip()
    return f'{etype} "{text[:30]}"' if text else etype


def _short(values: Any, limit: int = 3) -> str:
    vals = values if isinstance(values, (list, tuple)) else [values]
    vals = [str(v) for v in vals if v not in (None, "")]
    if len(vals) > limit:
        return ", ".join(vals[:limit]) + f" +{len(vals) - limit} more"
    return ", ".join(vals) or "(nothing)"


def describe_failure(cond: Dict[str, Any], ctx: Dict[str, Any]) -> str:
    """Why one condition doesn't match, e.g. 'TMDb ID is 1291595; needs: is one of 656908, 858035 +11 more'."""
    field = str(cond.get("field") or "").strip().lower()
    if not field:
        return "a condition has no field"
    if field.startswith("_"):
        return "uses a Kometa rule Simposter can't check"
    label = FIELD_LABELS.get(field, field)
    op = str(cond.get("op") or "eq").strip().lower()
    want = "" if op in ("exists", "not_exists") else " " + _short(cond.get("value"))
    needs = f"needs: {_OP_WORDS.get(op, op)}{want}"
    values = _condition_values(cond, ctx)
    if field in _REGIONAL_FIELDS:
        label = f"{label} ({condition_region(cond)})"
    if not values:
        notes = ctx.get("_notes") or {}
        key = ("ratings" if field in _rating_field_names() else "lists" if field in _LIST_FIELDS
               else regional_key(field, condition_region(cond)) if field in _REGIONAL_FIELDS else field)
        why = notes.get(key) or notes.get("filepath" if key in ("file_path", "filename") else key)
        if key == "lists" and not why:
            # The lists were checked; the item just isn't on any of them.
            return f"not on any list it checks; {needs}"
        return f"{label} is unknown{f' ({why})' if why else ''}; {needs}"
    actual = _short([PurePosixPath(str(v)).name if field in ("filepath", "file_path", "filename") else v for v in values])
    return f"{label} is {actual}; {needs}"


def prefetch_ratings_for_render(template_id: Optional[str], preset_id: Optional[str],
                                rating_keys: List[Any], is_tv: bool) -> int:
    """Before rendering many items with one preset (Batch Edit, auto-generate):
    when the preset's overlays use a rating, fetch the ratings of the items
    that have none cached (or only an out-of-date one) in MDBList batches of
    100, instead of one request per item during the renders. Items with fresh
    cached ratings cost nothing. Returns how many were fetched; never raises."""
    try:
        from . import mdblist_client as mdb
        from . import database as db
        if not mdb.has_key() or not template_id or not preset_id or not rating_keys:
            return 0
        preset = db.get_preset(template_id, preset_id) or {}
        config_ids: List[str] = []
        for opts in (preset.get("options") or {}, preset.get("season_options") or {}):
            for key in ("overlay_config_ids", "overlay_config_ids_below"):
                for cid in opts.get(key) or []:
                    if cid and cid not in config_ids:
                        config_ids.append(cid)
        if preset.get("overlay_config_id") and preset["overlay_config_id"] not in config_ids:
            config_ids.append(preset["overlay_config_id"])
        elements: List[Dict[str, Any]] = []
        for cid in config_ids:
            cfg = db.get_overlay_config(cid) or {}
            elements += [e for e in cfg.get("elements") or [] if isinstance(e, dict)]
            if cfg.get("conditions"):
                elements.append({"conditions": cfg["conditions"]})
        needs = needed_data(elements) if elements else {"ratings": False}
        if not needs["ratings"]:
            return 0
        from .server_ratings import mdblist_fields_wanted
        wanted = set(needs.get("rating_fields") or [])
        server_only = {"audience_rating", "critic_rating"} - mdblist_fields_wanted()
        if wanted and wanted <= server_only:
            return 0  # every rating these overlays use comes from the media server
        tmdb_ids = []
        for rk in rating_keys:
            tmdb_id, _tvdb = db.get_ids_for_rating_key(str(rk))
            if tmdb_id:
                tmdb_ids.append(tmdb_id)
        if not tmdb_ids:
            return 0
        fetched = mdb.prefetch_ratings("show" if is_tv else "movie", tmdb_ids)
        if fetched:
            from .config import logger
            logger.info("[MDBLIST] Fetched ratings for %d of %d item(s) in batches before rendering",
                        fetched, len(tmdb_ids))
        return fetched
    except Exception as e:
        from .config import logger
        logger.debug("[MDBLIST] Ratings prefetch before rendering failed: %s", e)
        return 0


def condition_facts(elements: List[Dict[str, Any]], ctx: Dict[str, Any]) -> Dict[str, List[str]]:
    """The item's current value for every field the elements' conditions check,
    {field: [values]} (file paths as file names, lists as list keys). Stored
    with a tracked poster so Overlay Refresh can say what changed."""
    fields = []
    facts: Dict[str, List[str]] = {}
    for element in elements or []:
        for cond in element.get("conditions") or []:
            field = str((cond or {}).get("field") or "").strip().lower() if isinstance(cond, dict) else ""
            if field in _REGIONAL_FIELDS:
                key = regional_key(field, condition_region(cond))
                if key not in facts:
                    facts[key] = sorted({str(v) for v in _condition_values(cond, ctx) if v not in (None, "")})
            elif field and not field.startswith("_") and field not in fields:
                fields.append(field)
    for field in fields:
        key = "list" if field in _LIST_FIELDS else "label" if field == "labels" else (
            "filepath" if field in ("file_path", "filename") else field)
        if key in facts:
            continue
        values = _field_values(field, ctx)
        if key == "filepath":
            values = [PurePosixPath(str(v).replace("\\", "/")).name for v in values]
        facts[key] = sorted({str(v) for v in values if v not in (None, "")})
    return facts


def _ctx_from_facts(facts: Dict[str, Any]) -> Dict[str, Any]:
    ctx: Dict[str, Any] = {}
    for field, values in (facts or {}).items():
        values = list(values or [])
        if field == "list":
            ctx["lists"] = values
        elif field == "label":
            ctx["labels"] = values
        elif field == "filepath":
            ctx["file_paths"] = values
        elif "@" in field or field == "network":
            ctx[field] = values
        else:
            nums = [_as_number(v) for v in values]
            ctx[field] = (nums[0] if nums and nums[0] is not None else values[0]) if len(values) == 1 else (values or None)
    return ctx


def fields_that_flipped(conditions: List[Dict[str, Any]], old: Dict[str, Any], new: Dict[str, Any]) -> set:
    """Fields whose change between two condition_facts() snapshots changes the
    outcome of at least one of `conditions` (e.g. joined a list a rule checks,
    or a rating crossed a rule's threshold)."""
    old_ctx, new_ctx = _ctx_from_facts(old), _ctx_from_facts(new)
    flipped = set()
    for cond in conditions or []:
        if not isinstance(cond, dict):
            continue
        field = str(cond.get("field") or "").strip().lower()
        key = "list" if field in _LIST_FIELDS else "label" if field == "labels" else (
            "filepath" if field in ("file_path", "filename") else
            regional_key(field, condition_region(cond)) if field in _REGIONAL_FIELDS else field)
        if key in flipped or key not in old or key not in new:
            continue
        if check_condition(cond, old_ctx) != check_condition(cond, new_ctx):
            flipped.add(key)
    return flipped


def explain_selection(elements: List[Dict[str, Any]], ctx: Dict[str, Any]) -> List[Tuple[Dict[str, Any], Optional[str]]]:
    """[(element, None if drawn else why not)], using the same rules as select_elements()."""
    reasons: Dict[int, Optional[str]] = {}
    passing: List[Dict[str, Any]] = []
    for element in elements:
        labels_lower = [label.lower() for label in ctx.get("labels") or []]
        show, hide = element.get("show_if_label"), element.get("hide_if_label")
        if show and str(show).lower() not in labels_lower:
            reasons[id(element)] = f'needs the label "{show}"'
            continue
        if hide and str(hide).lower() in labels_lower:
            reasons[id(element)] = f'has the label "{hide}"'
            continue
        failed = next((c for c in element.get("conditions") or [] if isinstance(c, dict) and not check_condition(c, ctx)), None)
        if failed is not None:
            reasons[id(element)] = describe_failure(failed, ctx)
            continue
        passing.append(element)

    winners: Dict[str, Tuple[float, int]] = {}
    for idx, element in enumerate(passing):
        group = element.get("group")
        if group:
            weight = _as_number(element.get("weight")) or 0.0
            best = winners.get(group)
            if best is None or weight > best[0]:
                winners[group] = (weight, idx)
    kept: List[Dict[str, Any]] = []
    for idx, element in enumerate(passing):
        group = element.get("group")
        if group and winners.get(group, (None, idx))[1] != idx:
            reasons[id(element)] = f'another layer won in set "{group}" ({element_label(passing[winners[group][1]])})'
        else:
            kept.append(element)

    hiders: Dict[str, str] = {}
    for element in kept:
        for name in element.get("suppress") or []:
            hiders.setdefault(str(name), element_label(element))
    for element in kept:
        name = str(element.get("name") or "")
        if name and name in hiders:
            reasons[id(element)] = f"hidden by {hiders[name]}"
        else:
            reasons[id(element)] = None
    return [(e, reasons.get(id(e), "not drawn")) for e in elements]


def data_summary(ctx: Dict[str, Any], elements: List[Dict[str, Any]]) -> str:
    """The item data the rules were checked against, in a line."""
    parts: List[str] = []
    res = ctx.get("resolution")
    if res:
        parts.append(str(res).upper() if res in ("4k", "sd") else str(res))
    for key in ("video_codec", "audio_codec"):
        if ctx.get(key):
            parts.append(str(ctx[key]).upper())
    if ctx.get("audio_channels"):
        parts.append(f"{ctx['audio_channels']}ch")
    if ctx.get("audio_language"):
        parts.append(f"lang {ctx['audio_language']}")
    if ctx.get("edition"):
        parts.append(f'edition "{ctx["edition"]}"')
    for key, label in (("tmdb_id", "TMDb"), ("tvdb_id", "TVDB")):
        if ctx.get(key):
            parts.append(f"{label} {ctx[key]}")
    if ctx.get("labels"):
        parts.append("labels " + _short(ctx["labels"], 4))
    if ctx.get("file_paths"):
        parts.append("file " + PurePosixPath(str(ctx["file_paths"][0])).name)
    notes = dict(ctx.get("_notes") or {})
    needs = needed_data(elements)
    if needs["ratings"]:
        used = sorted({str(c.get("field")).lower() for e in elements for c in (e.get("conditions") or [])
                       if isinstance(c, dict) and str(c.get("field") or "").lower() in _rating_field_names()}
                      | {m.group(1) for e in elements for m in _VAR_RE.finditer(str(e.get("text") or ""))
                         if m.group(1) in _rating_field_names()})
        sources = ctx.get("_rating_sources") or {}
        shown = [f"{FIELD_LABELS.get(k, k)} {_format_value(ctx[k])}" + (f" (from {sources[k]})" if k in sources else "")
                 for k in used if ctx.get(k) not in (None, "")]
        parts.append("ratings: " + (", ".join(shown) if shown else notes.get("ratings") or "none found"))
    if needs["lists"]:
        parts.append("on lists: " + (_short(ctx.get("lists") or [], 3) if ctx.get("lists") else notes.get("lists") or "none"))
    if needs.get("added"):
        parts.append(f"added {ctx['days_since_added']} days ago" if ctx.get("days_since_added") not in (None, "")
                     else "date added: " + (notes.get("days_since_added") or "unknown"))
    if any(isinstance(c, dict) and str(c.get("field") or "").lower() == "today"
           for e in elements for c in (e.get("conditions") or [])):
        parts.append(f"today {ctx.get('today')}")
    if needs.get("release"):
        parts.append("released " + str(ctx.get("release_date") or notes.get("release_date") or "unknown"))
    if needs.get("status"):
        parts.append("status " + str(ctx.get("show_status") or notes.get("show_status") or "unknown"))
    if needs.get("network"):
        parts.append("network " + (_short(ctx.get("network"), 3) if ctx.get("network") else notes.get("network") or "unknown"))
    for region in needs.get("content_ratings") or []:
        key = regional_key("content_rating", region)
        vals = ctx.get(key) or []
        parts.append(f"rated {vals[0]} ({region})" if vals else f"{region} rating: {notes.get(key) or 'unknown'}")
    for region in needs.get("streaming") or []:
        key = regional_key("streaming", region)
        names = [v for v in (ctx.get(key) or []) if not str(v).isdigit()]
        parts.append(f"streaming ({region}): " + (_short(names, 3) if names else notes.get(key) or "none"))
    if needs["paths"] and notes.get("filepath"):
        parts.append("file: " + notes["filepath"])
    if needs.get("watched_by"):
        if ctx.get("watched_by") is not None:
            seen = ctx.get("watched_by") or []
            parts.append("watched by " + (_short(seen, 4) if seen else "none of " + _short(needs["watched_by"], 4)))
        else:
            parts.append("watched: " + (notes.get("watched_by") or "unknown"))
    if needs.get("awards_season"):
        # v2.1.1: e.g. "Oscars: up for 13, 98th Academy Awards in 40 days".
        from .awards_season import wanted_awards
        for award in wanted_awards(needs["awards_season"]):
            up = ctx.get(f"{award}_up_for")
            if up is None:
                parts.append(f"{award}: " + (notes.get("awards_season") or "unknown"))
            elif not up:
                parts.append(f"{award}: no nominations")
            elif ctx.get(f"{award}_days_to_ceremony") is not None:
                parts.append(f"{award}: up for {up}, {ctx.get(f'{award}_ceremony')} in {ctx[f'{award}_days_to_ceremony']} days")
            else:
                parts.append(f"{award}: won {ctx.get(f'{award}_won')} of {up} at {ctx.get(f'{award}_ceremony')}")
    if needs.get("facts"):
        shown, keys = [], []
        base_of = {"runtime_text": "runtime", "aspect_ratio_text": "aspect_ratio", "subtitles": "subtitle_language",
                   "subtitle_count": "subtitle_language", "post_credits_text": "post_credits"}
        for key in needs["facts"]:
            key = base_of.get(key, key)
            if key in keys or key == "awards_text":
                continue
            keys.append(key)
        for key in keys:
            value = ctx.get(key)
            if value in (None, "", []):
                continue
            shown.append(f"{FIELD_LABELS.get(key, key)} {_short(value, 4) if isinstance(value, list) else _format_value(value)}")
        why = [notes[k] for k in ("item_facts", "ratings_pack", "subtitle_language", "post_credits", "awards") if notes.get(k)]
        parts.append("item info: " + (", ".join(shown) if shown else "none found") + (f" ({'; '.join(why)})" if why else ""))
    return ", ".join(parts) or "no media info"
