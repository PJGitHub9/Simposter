"""Title page, "What your overlays see": the values overlay rules check for one
copy of a title, and what each overlay draws on it or why it draws nothing.

It asks the same code a real render asks (overlay_engine.build_context and
universal._prepare_overlays), so it can't disagree with the poster. Values come
from the database or the caches a render uses; a value that is in neither is
fetched once, like the next overlay check would. Nothing is sent."""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

from . import database as db
from . import overlay_engine as engine
from . import overlay_refresh as refresh

FILE, RATINGS, TITLE, OTHER = "File", "Ratings", "Title", "Other"
_CHANNELS = {"1": "Mono", "2": "Stereo", "3": "2.1", "6": "5.1", "7": "6.1", "8": "7.1"}
_CODECS = {"hevc": "HEVC (H.265)", "h264": "H.264", "av1": "AV1", "truehd": "TrueHD", "eac3": "E-AC3 (DD+)",
           "ac3": "AC3 (DD)", "dca": "DTS", "dts": "DTS", "dca-ma": "DTS-HD MA", "flac": "FLAC", "aac": "AAC"}
# The same value under another name in a rule or a text.
_SAME = {"video_resolution": "resolution", "file_path": "filepath", "filename": "filepath", "labels": "label",
         "list": "lists", "mdblist_list": "lists", "hdr_text": "hdr", "runtime_text": "runtime",
         "aspect_ratio_text": "aspect_ratio", "subtitles": "subtitle_language", "days_since_added": "added_date",
         "added": "added_date", "days_since_release": "release_date", "audio_language_text": "audio_language",
         "post_credits_text": "post_credits", "leaving": "removal_date", "leaving_date": "removal_date",
         "leaving_day": "removal_date", "leaving_days": "removal_date", "days_until_removal": "removal_date"}
_PERCENT = {"rt_critic", "rt_audience", "mdb_tomatoes_rating", "mdb_tomatoesaudience_rating"}
# Always shown when known: (field, group, only for "movie"/"tv").
_SHOWN: List[Tuple[str, str, str]] = [
    ("resolution", FILE, ""), ("hdr", FILE, ""), ("video_codec", FILE, ""), ("audio_codec", FILE, ""),
    ("audio_channels", FILE, ""), ("atmos", FILE, ""), ("audio_language", FILE, ""), ("subtitle_language", FILE, "movie"),
    ("aspect_ratio", FILE, "movie"), ("edition", FILE, "movie"), ("filepath", FILE, "movie"),
    ("audience_rating", RATINGS, ""), ("critic_rating", RATINGS, ""), ("imdb_rating", RATINGS, ""),
    ("tmdb_rating", RATINGS, ""), ("rt_critic", RATINGS, ""), ("rt_audience", RATINGS, ""),
    ("runtime", TITLE, ""), ("content_rating", TITLE, ""), ("release_date", TITLE, ""),
    ("show_status", TITLE, "tv"), ("network", TITLE, "tv"),
    ("added_date", TITLE, ""), ("label", TITLE, ""),
]
_LABELS = {"hdr": "HDR", "atmos": "Atmos", "filepath": "File name", "label": "Labels", "lists": "On lists",
           "subtitle_language": "Subtitles", "release_date": "Released", "added_date": "Added",
           "audio_channels": "Channels", "audio_language": "Language",
           "audience_rating": "Audience", "critic_rating": "Critics", "show_status": "Status",
           "rt_critic": "RT critics", "rt_audience": "RT audience", "imdb_rating": "IMDb", "tmdb_rating": "TMDb"}
_HIDDEN = {"today", "poster_level", "media_type", "title", "year", "media_server", "tmdb_id", "tvdb_id", "countdown"}
_ONLY = {f: only for f, _, only in _SHOWN if f in ("show_status", "network")}  # a movie never has these


def _name(field: str) -> str:
    return _SAME.get(field, field)


def _used(elements: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """{field: [countries]} the overlays' rules, texts and badges use."""
    from .templates.universal import _BADGE_DEFAULTS
    out: Dict[str, List[str]] = {}
    for e in elements:
        fields = [(str(c.get("field") or "").strip().lower(), c) for c in e.get("conditions") or [] if isinstance(c, dict)]
        fields += [(m.group(1), {}) for m in engine._VAR_RE.finditer(str(e.get("text") or ""))]
        if e.get("type") in _BADGE_DEFAULTS:
            fields.append((str(e.get("metadata_field") or _BADGE_DEFAULTS[e["type"]][0]), {}))
        if e.get("type") == "label_badge" or e.get("show_if_label") or e.get("hide_if_label"):
            fields.append(("label", {}))
        for field, cond in fields:
            if not field or field.startswith("_"):
                continue
            regions = out.setdefault(_name(field), [])
            if field in engine._REGIONAL_FIELDS and engine.condition_region(cond) not in regions:
                regions.append(engine.condition_region(cond))
    return out


def _show(field: str, ctx: Dict[str, Any], region: str = "") -> Tuple[str, str]:
    """(how the value reads, what a rule compares when that's something else)."""
    if field == "filepath":
        paths = [PurePosixPath(str(p).replace("\\", "/")).name for p in ctx.get("file_paths") or []]
        return (paths[0] + (f" +{len(paths) - 1} more" if len(paths) > 1 else "") if paths else ""), ""
    if field == "lists":
        return ", ".join(refresh._list_name(str(x)) for x in ctx.get("lists") or []), ""
    if field == "label":
        return ", ".join(str(x) for x in ctx.get("labels") or []), ""
    value = ctx.get(engine.regional_key(field, region) if region else field)
    if value in (None, "", []):
        return "", ""
    raw = ", ".join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value)
    text = raw
    if field == "resolution":
        text = raw.upper() if raw in ("4k", "sd") else raw
    elif field == "hdr":
        text = str(ctx.get("hdr_text") or raw)
    elif field == "runtime":
        text = str(ctx.get("runtime_text") or raw)
    elif field == "aspect_ratio":
        text = str(ctx.get("aspect_ratio_text") or raw)
    elif field == "subtitle_language":
        text = str(ctx.get("subtitles") or raw)
    elif field == "audio_channels":
        text = _CHANNELS.get(raw, raw)
    elif field in ("video_codec", "audio_codec"):
        text = _CODECS.get(raw.lower(), raw.upper())
    elif field == "audio_language":
        text = str(ctx.get("audio_language_text") or raw.upper())
    elif field == "added_date" and ctx.get("days_since_added") not in (None, ""):
        n = int(ctx["days_since_added"])
        text = "Today" if n == 0 else f"{n:,} day{'' if n == 1 else 's'} ago"
    elif field == "content_rating" or field == "streaming":
        first = value[0] if isinstance(value, (list, tuple)) else value
        text = str(first) if field == "content_rating" else ", ".join(
            str(v) for v in value if not str(v).isdigit())
    elif field in _PERCENT:
        text = f"{raw}%"
    elif isinstance(value, bool):
        text = "Yes" if value else "No"
    elif isinstance(value, float):
        text = engine._format_value(value, "#")
    elif field == "show_status":
        text = raw[:1].upper() + raw[1:]
    if text in ("yes", "no"):
        text = text.capitalize()
    return text, raw if raw.lower() != text.lower() else ""


def _why_unknown(field: str, region: str, ctx: Dict[str, Any]) -> str:
    notes = ctx.get("_notes") or {}
    if field == "lists":
        return notes.get("lists") or "on none of the lists your rules check"
    keys = [engine.regional_key(field, region) if region else field]
    if field in engine._rating_field_names():
        keys.append("ratings")
    if field in ("imdb_rating", "rt_critic", "rt_audience"):
        keys.append("ratings_pack")
    if field in ("aspect_ratio", "subtitle_language", "hdr", "runtime"):
        keys.append("item_facts")
    return next((str(notes[k]) for k in keys if notes.get(k)), "")


def _plain(why: str) -> str:
    """List addresses in a reason as list names."""
    return re.sub(r"https?://[^\s,;]+", lambda m: f'"{refresh._list_name(m.group(0))}"', why)


def _values(ctx: Dict[str, Any], used: Dict[str, List[str]], is_tv: bool, labels: List[str]) -> List[Dict[str, Any]]:
    groups = {f: g for f, g, _ in _SHOWN}
    kind = "tv" if is_tv else "movie"
    fields = [f for f, _, only in _SHOWN if only in ("", kind) or (f in used and f not in _ONLY)]
    for f in used:
        if f not in fields and f not in _HIDDEN and _ONLY.get(f, kind) == kind:
            fields.append(f)
    sources = ctx.get("_rating_sources") or {}
    out = []
    for field in fields:
        regions = (used.get(field) or ["US"]) if field in engine._REGIONAL_FIELDS else [""]
        for region in regions:
            text, raw = _show(field, ctx, region)
            unseen = field == "label" and not text and labels
            if unseen:  # posters are drawn without the title's labels
                text = ", ".join(labels)
            if not text and field not in used:
                continue
            group = groups.get(field) or (RATINGS if field in engine._rating_field_names() else
                                          TITLE if field in ("lists", "watched_by") else OTHER)
            label = _LABELS.get(field) or engine.FIELD_LABELS.get(field) or field.replace("_", " ").capitalize()
            row = {"field": field, "label": label + (f" ({region})" if region and (region != "US" or len(regions) > 1) else ""),
                   "group": group, "value": text, "used": field in used}
            if raw:
                row["raw"] = raw
            if unseen and field in used:
                row["note"] = "label rules don't see these on posters"
                row["warn"] = True
            elif text and field in sources:
                row["note"] = f"from {sources[field]}"
            if not text:
                row["note"] = _why_unknown(field, region, ctx)
            out.append(row)
    order = [FILE, RATINGS, TITLE, OTHER]
    return sorted(out, key=lambda r: order.index(r["group"]))


def _missing_text(element: Dict[str, Any], meta: Dict[str, Any], ctx: Dict[str, Any]) -> Optional[str]:
    """A layer whose rules pass still draws nothing without its value."""
    from .templates.universal import _BADGE_DEFAULTS
    text = element.get("text")
    if isinstance(text, str) and "{" in text and element.get("type") not in _BADGE_DEFAULTS \
            and engine.fill_text(text, ctx, element) is None:
        gone = [m.group(1) for m in engine._VAR_RE.finditer(text) if ctx.get(m.group(1)) in (None, "", [])]
        return "no value for " + (", ".join(engine.FIELD_LABELS.get(g, g) for g in gone) or "its text")
    if element.get("type") in _BADGE_DEFAULTS:
        field = element.get("metadata_field") or _BADGE_DEFAULTS[element["type"]][0]
        if ctx.get(field) in (None, "") and meta.get(field) in (None, ""):
            return f"no {engine.FIELD_LABELS.get(field, field)} for this title"
    return None


def _overlays(options: Dict[str, Any], template_id: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """([{id, name, layers, drawn, skipped}], every element with rules)."""
    from .templates.universal import _element_value, _prepare_overlays
    ids = list(options.get("overlay_config_ids") or [])
    below = [c for c in options.get("overlay_config_ids_below") or [] if c in ids]
    rows: Dict[str, Dict[str, Any]] = {}
    checked: List[Dict[str, Any]] = []
    for bucket, preset in ((below, None), ([c for c in ids if c not in below], options.get("preset_id"))):
        if not bucket and not preset:
            continue
        meta, ctx, selected = _prepare_overlays(preset, template_id, engine.overlay_metadata(options), bucket, log=False)
        if ctx is None:
            continue
        checked += ctx.get("_condition_elements") or []
        layers, owner = ctx["_layers"], ctx.get("_element_config") or {}
        picked = {id(e) for e in selected}
        why = {id(e): reason for e, reason in engine.explain_selection(layers["eligible"], ctx)}
        for e in layers["every"]:
            cid = owner.get(id(e)) or ""
            row = rows.setdefault(cid, {"id": cid, "name": (db.get_overlay_config(cid) or {}).get("name") or cid,
                                        "layers": 0, "drawn": [], "skipped": []})
            row["layers"] += 1
            label = engine.element_label(e)
            reason = _missing_text(e, meta, ctx) if id(e) in picked else (
                layers["gated"].get(id(e)) or why.get(id(e)) or "not drawn")
            if reason:
                row["skipped"].append({"label": label, "why": _plain(reason)})
            else:
                value = _element_value(e, meta, ctx).split("avatar:")[0].strip()
                row["drawn"].append({"label": label, "value": value})
    return sorted(rows.values(), key=lambda r: not r["drawn"]), checked


def for_copy(server_id: str, rating_key: str, is_tv: bool, template_id: str = "", preset_id: str = "") -> Dict[str, Any]:
    """`template_id`/`preset_id`: the plan's design, used while no poster with
    overlays was sent to this copy ("planned")."""
    from .config import inject_plex_media_metadata
    state = db.get_overlay_state(server_id, rating_key, None)
    if state and (state.get("is_collection") or not refresh.state_overlay_ids(state)):
        state = None
    planned = False
    if state:
        options, template_id = refresh._fresh_options(state), state["template_id"]
    else:
        tmdb_id, _ = db.get_ids_for_rating_key(rating_key)
        preset = db.get_preset(template_id, preset_id) if template_id and preset_id else None
        options = {**((preset or {}).get("options") or {}), "metadata": {}}
        if preset:
            options["preset_id"] = preset_id
        inject_plex_media_metadata(options, rating_key, tmdb_id=tmdb_id, is_tv=is_tv, log_prefix="[OVERLAY_DATA] ")
        options["metadata"] = dict(options.get("metadata") or {}, media_server=server_id)
        planned = True
    options["metadata"].update(_preview=True, _item_server_id=server_id)  # never wait for Wikidata here
    options["metadata"].setdefault("rating_key", rating_key)
    options["metadata"].setdefault("media_type", "tv" if is_tv else "movie")
    overlays, elements = _overlays(options, template_id)
    used = _used(elements)
    # What the page always shows, asked for the way a rule would.
    base = [{"field": f, "op": "exists"} for f, _, only in _SHOWN
            if only in ("", "tv" if is_tv else "movie") and not (f in engine._REGIONAL_FIELDS and used.get(f))]
    ctx = engine.build_context(engine.overlay_metadata(options), needs_paths=True, elements=elements + [{"conditions": base}])
    labels = (db.get_tv_labels if is_tv else db.get_movie_labels)(rating_key)
    change = ""
    if state:
        checked = refresh.check_state(state)
        change = (checked["reason"] or "the overlays changed") if checked["changed"] else ""
    return {"server_id": server_id, "rating_key": rating_key, "planned": planned, "change": change,
            "values": _values(ctx, used, is_tv, labels), "overlays": overlays}

