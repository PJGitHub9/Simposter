"""Designs pages: "Before you save" for an overlay, and where presets are used.

Both only read the local database. Nothing is rendered, sent or fetched.

POST /design-impact works out what an edit of an overlay changes on the titles
that already have it, by running the overlay engine's own rule functions twice
(the saved overlay, then the edited one) on the values recorded at the last
send. A rule that needs a value nothing recorded makes that title "can't be
told until checked"."""
import datetime
import json
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter

from .. import database as db
from .. import overlay_engine as oe
from .. import overlay_refresh as refresh
from ..config import logger
from ..schemas import OverlayConfigSaveRequest

router = APIRouter(prefix="/design-impact", tags=["design-impact"])

LOG = "[DESIGN_IMPACT]"
_LIST_LIMIT = 500


# --------------------------------------------------------------------------
# Overlays as saved and as edited
# --------------------------------------------------------------------------

def _clean(value: Any) -> Any:
    """Without unset settings, so a stored layer compares equal to the same
    layer coming from the editor."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v not in (None, "", [], {})}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _draft(req: OverlayConfigSaveRequest, old: Dict[str, Any]) -> Dict[str, Any]:
    """The overlay as saving `req` would store it."""
    return {
        **old,
        "elements": [e.model_dump() for e in req.elements],
        "streaming_region": req.streaming_region,
        "conditions": old.get("conditions") or [] if req.conditions is None else req.conditions,
    }


def _rules(cfg: Dict[str, Any]) -> str:
    """Everything that decides WHICH layers are drawn."""
    elements = cfg.get("elements") or []
    named = any(e.get("suppress") for e in elements)
    keys = ("conditions", "show_if_label", "hide_if_label", "group", "weight", "suppress") + (("name",) if named else ())
    return json.dumps(_clean([cfg.get("conditions") or [], [{k: e.get(k) for k in keys} for e in elements]]),
                      sort_keys=True, default=str)


def _look(element: Dict[str, Any]) -> str:
    from ..templates.universal import element_design
    return json.dumps(_clean(element_design(element)), sort_keys=True, default=str)


def _match(old: List[dict], new: List[dict]) -> Dict[int, int]:
    """{new index: old index} for layers that are the same layer: identical,
    else the same name, else the same type."""
    out: Dict[int, int] = {}
    used: Set[int] = set()
    keys = (lambda e: json.dumps(_clean(e), sort_keys=True, default=str),
            lambda e: (e.get("type"), oe.element_label(e)),
            lambda e: e.get("name") or e.get("type"))
    for key in keys:
        for n, element in enumerate(new):
            if n in out:
                continue
            for o, before in enumerate(old):
                if o not in used and key(before) == key(element):
                    out[n] = o
                    used.add(o)
                    break
    return out


# --------------------------------------------------------------------------
# What is recorded about a title
# --------------------------------------------------------------------------

def _rule_key(cond: Dict[str, Any]) -> str:
    from ..title_card_overlays import _fact_key
    return _fact_key(cond)


def _list_keys(cond: Dict[str, Any]) -> Set[str]:
    from ..list_sources import normalize_list_key
    target = cond.get("value")
    targets = target if isinstance(target, list) else [target]
    return {str(normalize_list_key(t) or t) for t in targets if t not in (None, "")}


def _context(title: Dict[str, Any], old_conditions: List[dict]) -> Tuple[Dict[str, Any], Set[str], Set[str], Set[str]]:
    """(rule context, fields whose value is known, lists checked at the last
    send, watcher names asked about then), from the database only."""
    from ..title_card_overlays import _facts_ctx
    facts = title.get("facts") or {}
    ctx = _facts_ctx(facts)
    known = set(facts)
    today = datetime.date.today()
    # "days since/until" values were true on the day of the send only.
    if str(title.get("updated_at") or "")[:10] != today.isoformat():
        known -= {k for k in known if k.startswith("days_")}
    # Recorded file paths are file names only; rules may match on folders.
    known.discard("filepath")
    ctx.pop("file_paths", None)
    meta_key = title.get("meta_key")
    base = title.get("base") or {}
    if meta_key:
        try:
            paths = db.get_file_paths(str(meta_key))
            if paths:
                ctx["file_paths"] = paths
                known.add("filepath")
        except Exception:
            pass
        try:
            for k, v in (db.get_cached_media_info(str(meta_key)) or {}).items():
                if v not in (None, "") and k not in facts:
                    ctx[k] = v
                    known.add(k)
        except Exception:
            pass
        try:
            added = db.get_added_at_for_rating_key(str(meta_key))
            if added:
                when = datetime.datetime.fromtimestamp(float(added)).date()
                ctx["added_date"] = when.isoformat()
                ctx["days_since_added"] = max(0, (today - when).days)
                known |= {"added_date", "days_since_added"}
        except Exception:
            pass
    if ctx.get("video_resolution") and "resolution" not in known:
        ctx["resolution"] = oe.normalize_resolution(ctx["video_resolution"])
        known.add("resolution")
    if "label" not in known and "labels" in base:
        ctx["labels"] = [str(x) for x in base.get("labels") or []]
        known.add("label")
    for field in ("title", "year", "media_type", "season_number"):
        value = title.get(field)
        if value not in (None, ""):
            ctx.setdefault(field, value)
            known.add(field)
    ctx["poster_level"] = title["level"]
    ctx["media_server"] = oe.media_server_values(title["server_id"])
    ctx["today"] = today.isoformat()
    known |= {"poster_level", "media_server", "today"}

    lists: Set[str] = set()
    watchers: Set[str] = set()
    from ..watched_state import rule_names
    for c in old_conditions:
        if _rule_key(c) == "list":
            lists |= _list_keys(c)
        elif str(c.get("field") or "").strip().lower() == "watched_by":
            for t in c["value"] if isinstance(c.get("value"), list) else [c.get("value")]:
                watchers |= {str(n).casefold() for n in rule_names(t)}
    return ctx, known, lists, watchers


def _check(cond: Dict[str, Any], info: Tuple) -> Optional[bool]:
    """One rule: True, False, or None when the value it needs isn't recorded."""
    ctx, known, lists, watchers = info
    key = _rule_key(cond)
    if key not in known:
        return None
    if key == "list" and not _list_keys(cond) <= lists:
        return None
    if key == "watched_by":
        from ..watched_state import rule_names
        value = cond.get("value")
        names = {str(n).casefold() for t in (value if isinstance(value, list) else [value]) for n in rule_names(t)}
        # An empty record can also mean the server couldn't say.
        if not ctx.get("watched_by") or not names <= watchers:
            return None
    return oe.check_condition(cond, ctx)


def _all(results: List[Optional[bool]]) -> Optional[bool]:
    if any(r is False for r in results):
        return False
    return None if any(r is None for r in results) else True


def _layer_passes(element: Dict[str, Any], info: Tuple) -> Optional[bool]:
    results = [_check(c, info) for c in element.get("conditions") or [] if isinstance(c, dict)]
    if element.get("show_if_label") or element.get("hide_if_label"):
        results.append(oe._labels_pass(element, info[0]) if "label" in info[1] else None)
    return _all(results)


def _select(configs: List[Tuple[str, Dict[str, Any]]], info: Tuple) -> Optional[List[dict]]:
    """The layers drawn, across every overlay of the title (groups and hiding
    reach across them, as in a render). None: can't be told."""
    passing: List[dict] = []
    for _cid, cfg in configs:
        gate = _all([_check(c, info) for c in cfg.get("conditions") or [] if isinstance(c, dict)])
        if gate is False:
            continue
        for element in cfg.get("elements") or []:
            result = _layer_passes(element, info)
            if result is False:
                continue
            if result is None or gate is None:
                return None
            passing.append(element)
    return oe.select_elements(passing, info[0])


def _draws_something(element: Dict[str, Any], info: Tuple) -> Optional[bool]:
    """Would a newly selected layer show anything? A badge with no value, or
    text with an empty {variable}, draws nothing."""
    from ..templates.universal import _BADGE_DEFAULTS
    ctx = info[0]
    etype = element.get("type")
    if etype in _BADGE_DEFAULTS:
        field = element.get("metadata_field") or _BADGE_DEFAULTS[etype][0]
        value = ctx.get(field)
        if value in (None, ""):
            return None
        modes = element.get("badge_modes") or {}
        return (modes.get(str(value).lower()) or modes.get("__other__")) != "none"
    text = element.get("text")
    if isinstance(text, str) and "{" in text:
        return True if oe.fill_text(text, ctx, element) is not None else None
    return True


def _recorded_layers(cfg: Dict[str, Any], summary: List[dict]) -> Tuple[Set[int], Set[int]]:
    """(indexes of the saved overlay's layers on the poster, indexes that may
    or may not be there), from what the send recorded."""
    from ..templates.universal import _element_label, element_design
    import hashlib
    elements = cfg.get("elements") or []
    designs = {e.get("design") for e in summary}
    labels = [e.get("label") for e in summary]
    drawn: Set[int] = set()
    unsure: Set[int] = set()
    by_label: Dict[str, List[int]] = {}
    for i, element in enumerate(elements):
        by_label.setdefault(_element_label(element), []).append(i)
    for label, idxs in by_label.items():
        count = labels.count(label)
        if not count:
            continue
        exact = [i for i in idxs if hashlib.sha1(json.dumps(element_design(elements[i]), sort_keys=True, default=str)
                                                  .encode()).hexdigest()[:12] in designs]
        if len(idxs) <= count:
            drawn.update(idxs)
        elif len(exact) == count:
            drawn.update(exact)
        else:
            unsure.update(idxs)
    return drawn, unsure


def judge(title: Dict[str, Any], config_id: str, old: Dict[str, Any], new: Dict[str, Any],
          others: Dict[str, Optional[Dict[str, Any]]]) -> Tuple[str, List[str]]:
    """("change" | "same" | "unknown", ["adds X", "removes X", ...])."""
    old_layers = old.get("elements") or []
    new_layers = new.get("elements") or []
    pairs = _match(old_layers, new_layers)
    region_changed = (old.get("streaming_region") or "US") != (new.get("streaming_region") or "US")

    def differs(n: int, o: int) -> bool:
        return _look(old_layers[o]) != _look(new_layers[n])

    if _rules(old) == _rules(new) and len(old_layers) == len(new_layers):
        # The same layers are drawn as before; only how they look can differ.
        if title.get("summary") is None:
            return "unknown", []
        drawn, unsure = _recorded_layers(old, title["summary"])
        words = []
        for n in range(len(new_layers)):
            o = pairs.get(n, n)
            if not differs(n, o) and not (region_changed and _uses_region(new_layers[n])):
                continue
            if o in unsure:
                return "unknown", []
            if o in drawn:
                words.append(f"changes {oe.element_label(new_layers[n])}")
        return ("change", words) if words else ("same", [])

    ids = title["ids"]
    saved = {cid: (old if cid == config_id else others.get(cid)) for cid in ids}
    edited = {cid: (new if cid == config_id else others.get(cid)) for cid in ids}
    conditions = [c for cfg in saved.values() if cfg
                  for c in (cfg.get("conditions") or []) + [c for e in cfg.get("elements") or []
                                                            for c in e.get("conditions") or []]
                  if isinstance(c, dict)]
    info = _context(title, conditions)
    words: List[str] = []
    for bucket in title["buckets"]:
        if config_id not in bucket:
            continue
        before = _select([(c, saved[c]) for c in bucket if saved.get(c)], info)
        after = _select([(c, edited[c]) for c in bucket if edited.get(c)], info)
        if before is None or after is None:
            return "unknown", []
        was = {i for i, e in enumerate(old_layers) if any(e is x for x in before)}
        now = {i for i, e in enumerate(new_layers) if any(e is x for x in after)}
        for n in sorted(now):
            o = pairs.get(n)
            if o is None or o not in was:
                shows = _draws_something(new_layers[n], info)
                if shows is None:
                    return "unknown", []
                if shows:
                    words.append(f"adds {oe.element_label(new_layers[n])}")
            elif differs(n, o) or (region_changed and _uses_region(new_layers[n])):
                words.append(f"changes {oe.element_label(new_layers[n])}")
        kept = {pairs[n] for n in now if n in pairs}
        words += [f"removes {oe.element_label(old_layers[o])}" for o in sorted(was - kept)]
        order = [pairs[n] for n in sorted(now) if pairs.get(n) in was]
        if order != sorted(order):
            words.append("changes the layer order")
    words = list(dict.fromkeys(words))
    return ("change", words) if words else ("same", [])


def _uses_region(element: Dict[str, Any]) -> bool:
    return element.get("type") == "streaming_platform_badge" or str(element.get("image_source") or "").startswith("streaming")


# --------------------------------------------------------------------------
# The titles that have the overlay
# --------------------------------------------------------------------------

def _buckets(ids: List[str], below: List[str], linked: Optional[str]) -> List[List[str]]:
    under = [c for c in below if c in ids]
    over = [c for c in ids if c not in under]
    if linked and linked not in over:
        over = [linked] + over
    return [b for b in (under, over) if b]


def _poster_titles(config_id: str) -> List[Dict[str, Any]]:
    out = []
    for s in db.get_all_overlay_states():
        ids = refresh.state_overlay_ids(s)
        if config_id not in ids or refresh._is_collection_state(s):
            continue
        opts = s.get("options") or {}
        linked = None
        if s.get("preset_id") and s.get("template_id"):
            linked = (db.get_preset(s["template_id"], s["preset_id"]) or {}).get("overlay_config_id")
        season = s.get("season_index")
        base = opts.get("_base_metadata") or {}
        out.append({
            "kind": "poster", "server_id": s["server_id"], "library_id": str(s.get("library_id")),
            "name": refresh._display_title(s), "ids": ids,
            "buckets": _buckets([str(c) for c in opts.get("overlay_config_ids") or []],
                                [str(c) for c in opts.get("overlay_config_ids_below") or []], linked),
            "facts": opts.get("_facts"), "base": base, "summary": s.get("summary"),
            "meta_key": s.get("meta_rating_key") or s.get("rating_key"), "updated_at": s.get("updated_at"),
            "title": s.get("title"), "year": s.get("year"), "media_type": s.get("media_type"),
            "season_number": season if season is not None else base.get("season_number"),
            "level": "season" if season is not None else ("series" if s.get("media_type") == "tv" else "movie"),
        })
    return out


def _loads(value: Any) -> Any:
    try:
        return json.loads(value) if value else None
    except (TypeError, ValueError):
        return None


def _wide_titles(config_id: str) -> List[Dict[str, Any]]:
    """Title cards and thumb art drawn through a preset that has the overlay."""
    from .. import thumb_overlays, title_card_overlays
    out: List[Dict[str, Any]] = []
    for module, kind in ((title_card_overlays, "card"), (thumb_overlays, "thumb")):
        presets = set(module.presets_using(config_id))
        if not presets:
            continue
        with db.get_db() as conn:
            module._ensure(conn)
            sql = "SELECT * FROM title_card_overlays" if kind == "card" else "SELECT * FROM thumb_overlays WHERE kind = ?"
            rows = [dict(r) for r in conn.execute(sql, () if kind == "card" else (thumb_overlays.SERVER,)).fetchall()]
        lists = {p: (title_card_overlays.preset_lists(p) if kind == "card" else (thumb_overlays.preset_ids(p), []))
                 for p in presets}
        for r in rows:
            preset = str(r.get("preset_id") or "")
            if preset not in presets or not r.get("group_id"):
                continue
            ids, below = lists[preset]
            label = str(r.get("label") or r.get("item_id"))
            show = label.rsplit(" S", 1)[0] if kind == "card" and " S" in label else label
            out.append({
                "kind": kind, "server_id": r["server_id"], "group_id": r["group_id"], "name": show,
                "ids": [str(c) for c in ids], "buckets": _buckets([str(c) for c in ids], [str(c) for c in below], None),
                "facts": _loads(r.get("facts")), "base": {}, "summary": _loads(r.get("summary")),
                "meta_key": None, "updated_at": r.get("updated_at"), "title": show, "year": None,
                "media_type": "tv" if kind == "card" else r.get("media_type"),
                "season_number": r.get("season"), "level": "episode" if kind == "card" else
                ("series" if r.get("media_type") == "tv" else "movie"),
            })
    return out


def _schedule(group: Dict[str, Any]) -> Dict[str, Any]:
    from .. import scheduler
    cfg = group.get("overlayRefresh") or {}
    job = scheduler.get_overlay_refresh_schedule(group.get("id")) if cfg.get("enabled") else None
    return {"scheduled": bool(cfg.get("enabled") and cfg.get("scheduleCron")),
            "next_run": (job or {}).get("next_run_time")}


def impact(req: OverlayConfigSaveRequest) -> Dict[str, Any]:
    from ..media_server import get_server_label
    from ..notify_lines import library_name
    old = db.get_overlay_config(req.id)
    empty = {"in_use": False, "total": 0, "change": 0, "same": 0, "unknown": 0,
             "titles": [], "servers": [], "groups": []}
    if not old:
        return empty
    new = _draft(req, old)
    titles = _poster_titles(req.id) + _wide_titles(req.id)

    # Only titles in a library group: those are the ones a refresh sends to.
    groups = (db.get_ui_settings() or {}).get("libraryGroups") or []
    by_pair = {pair: g for g in groups for pair in refresh.group_pairs(g)}
    by_id = {g.get("id"): g for g in groups}

    others: Dict[str, Optional[Dict[str, Any]]] = {}
    units: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for t in titles:
        group = by_id.get(t["group_id"]) if t.get("group_id") else by_pair.get((t["server_id"], t.get("library_id")))
        if not group:
            continue
        for cid in t["ids"]:
            if cid not in others:
                others[cid] = db.get_overlay_config(cid)
        try:
            status, words = judge(t, req.id, old, new, others)
        except Exception as e:
            logger.debug("%s %s: %s", LOG, t.get("name"), e)
            status, words = "unknown", []
        unit = units.setdefault((str(group.get("id")), t["kind"], t["name"]), {
            "title": t["name"], "kind": t["kind"], "status": "same", "words": [], "servers": [],
            "group_id": group.get("id")})
        label = get_server_label(t["server_id"])
        if label not in unit["servers"]:
            unit["servers"].append(label)
        # A title changes when any copy (server, or episode of a show) does.
        rank = {"same": 0, "unknown": 1, "change": 2}
        if rank[status] > rank[unit["status"]]:
            unit["status"] = status
        unit["words"] = list(dict.fromkeys(unit["words"] + words))

    found = list(units.values())
    if not found:
        return empty
    changing = sorted((u for u in found if u["status"] == "change"), key=lambda u: u["title"].lower())
    unknown = sorted((u for u in found if u["status"] == "unknown"), key=lambda u: u["title"].lower())
    sending = changing + unknown
    group_ids = list(dict.fromkeys(u["group_id"] for u in (sending or found)))
    return {
        "in_use": True,
        "total": len(found),
        "change": len(changing),
        "unknown": len(unknown),
        "same": len(found) - len(changing) - len(unknown),
        "titles": [{k: u[k] for k in ("title", "kind", "words")} for u in changing[:_LIST_LIMIT]],
        "servers": sorted({s for u in sending for s in u["servers"]}),
        "groups": [{"id": gid, "name": library_name(str(gid)) or "Unnamed library group", **_schedule(by_id[gid])}
                   for gid in group_ids],
    }


@router.post("")
def api_design_impact(req: OverlayConfigSaveRequest):
    """What saving this overlay would change on the titles that have it."""
    return impact(req)


@router.get("/preset-usage")
def api_design_preset_usage():
    """{preset_id: {libraries: [names], rules: [{name, library}]}} from the
    library groups' settings."""
    from .overlay_config import _preset_places
    places = _preset_places((db.get_ui_settings() or {}).get("libraryGroups") or [])
    out: Dict[str, Any] = {}
    for preset_id, found in places.items():
        out[preset_id] = {
            "libraries": sorted({library for kind, _name, library in found if kind == "library"}),
            "rules": [{"name": name, "library": library} for kind, name, library in sorted(found) if kind == "rule"],
        }
    return {"presets": out}
