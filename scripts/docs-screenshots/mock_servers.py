"""Stand-in Plex, Jellyfin and TMDb servers for the docs screenshots.

They answer the requests Simposter makes with the made-up titles in
demo_data.py, and keep uploaded images in memory so a sent poster shows up as
the server's own. Nothing here talks to the internet.

    python mock_servers.py   # Plex on :32400, Jellyfin on :8096, TMDb on :8091
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import quoteattr

sys.path.insert(0, str(Path(__file__).parent))
import demo_data as D  # noqa: E402

PLEX_PORT = 32400
TMDB_PORT = 8091
TMDB_IMG = f"http://localhost:{TMDB_PORT}/img"
NOW = int(time.time())

# ---- Plex model ---------------------------------------------------------
# rating keys: movies 1000+i, collections 1500+i, shows 2000+i*100,
# seasons show+season, episodes show*100+season*20+episode (kept unique)
SECTIONS = [dict(key="1", title="Movies", type="movie"), dict(key="2", title="TV Shows", type="show")]
ITEMS: dict[str, dict] = {}
UPLOADS: dict[tuple[str, str], bytes] = {}
LABELS: dict[str, set] = {}

for i, m in enumerate(D.MOVIES):
    rk = str(1000 + i)
    ITEMS[rk] = dict(kind="movie", rk=rk, section="1", data=m, added=NOW - i * 86400 * 3)
    LABELS[rk] = {"Overlay"} if i % 4 == 0 else set()
for i, c in enumerate(D.COLLECTIONS):
    rk = str(1500 + i)
    ITEMS[rk] = dict(kind="collection", rk=rk, section="1", data=c, added=NOW - 86400 * 40,
                     children=[str(1000 + [m["id"] for m in D.MOVIES].index(x)) for x in c["movies"]])
for si, s in enumerate(D.SHOWS):
    rk = str(2000 + si * 100)
    ITEMS[rk] = dict(kind="show", rk=rk, section="2", data=s, added=NOW - si * 86400 * 5, index=si)
    LABELS[rk] = set()
    for season in range(1, s["seasons"] + 1):
        srk = str(int(rk) + season)
        ITEMS[srk] = dict(kind="season", rk=srk, section="2", data=s, show=rk, season=season)
        for ep in range(1, s["episodes"] + 1):
            erk = str(int(rk) * 100 + season * 20 + ep)
            ITEMS[erk] = dict(kind="episode", rk=erk, section="2", data=s, show=rk, season_rk=srk,
                              season=season, episode=ep, title=D.episode_title(si, season, ep))


def _x(**attrs) -> str:
    return " ".join(f"{k}={quoteattr(str(v))}" for k, v in attrs.items() if v is not None)


def _movie_file(m) -> str:
    ed = f" {{edition-{m['edition']}}}" if m.get("edition") else ""
    q = {"4k": "Bluray-2160p", "1080": "Bluray-1080p", "720": "WEBDL-720p"}[m["res"]]
    hdr = " DV HDR10" if m["res"] == "4k" else ""
    return f"/data/movies/{m['title']} ({m['year']}){ed}/{m['title']} ({m['year']}){ed} [{q}{hdr}][{m['audio'].upper()} {m['ch']}.1][{m['codec']}].mkv"


def _xml_item(it, detail=False) -> str:
    rk, d = it["rk"], it["data"]
    labels = "".join(f"<Label tag={quoteattr(t)}/>" for t in sorted(LABELS.get(rk, ())))
    thumb = f"/library/metadata/{rk}/thumb/{NOW}"
    if it["kind"] == "movie":
        media = (f"<Media {_x(videoResolution=d['res'], videoCodec=d['codec'], audioCodec=d['audio'], audioChannels=d['ch'])}>"
                 f"<Part {_x(file=_movie_file(d))}>"
                 f"<Stream {_x(streamType=1, codec=d['codec'], displayTitle=d['res'].upper())}/>"
                 f"<Stream {_x(streamType=2, codec=d['audio'], channels=d['ch'], languageCode='eng', language='English')}/>"
                 f"</Part></Media>")
        return (f"<Video {_x(ratingKey=rk, key=f'/library/metadata/{rk}', type='movie', title=d['title'], year=d['year'], addedAt=it['added'], thumb=thumb, art=f'/library/metadata/{rk}/art/{NOW}', librarySectionID=1, librarySectionTitle='Movies', editionTitle=d.get('edition'), audienceRating='7.8', rating='8.1', studio='Lantern Bay Pictures', contentRating='PG-13')}>"
                f"<Guid id=\"tmdb://{d['id']}\"/><Guid id=\"imdb://tt99{d['id']}\"/>{labels}{media}</Video>")
    if it["kind"] == "collection":
        return f"<Directory {_x(ratingKey=rk, key=f'/library/collections/{rk}/children', type='collection', subtype='movie', title=d['title'], addedAt=it['added'], thumb=thumb, childCount=len(it['children']), librarySectionID=1)}/>"
    if it["kind"] == "show":
        leaf = d["seasons"] * d["episodes"]
        return (f"<Directory {_x(ratingKey=rk, key=f'/library/metadata/{rk}/children', type='show', title=d['title'], year=d['year'], addedAt=it['added'], thumb=thumb, art=f'/library/metadata/{rk}/art/{NOW}', childCount=d['seasons'], leafCount=leaf, librarySectionID=2, librarySectionTitle='TV Shows', audienceRating='8.4', studio='Northwind Television')}>"
                f"<Guid id=\"tmdb://{d['id']}\"/><Guid id=\"tvdb://{d['tvdb']}\"/>{labels}"
                f"<Location path=\"/data/tv/{d['title']} ({d['year']})\"/></Directory>")
    if it["kind"] == "season":
        season_title = "Season %d" % it["season"]
        return f"<Directory {_x(ratingKey=rk, key=f'/library/metadata/{rk}/children', parentRatingKey=it['show'], type='season', title=season_title, index=it['season'], parentTitle=d['title'], thumb=thumb, leafCount=d['episodes'])}/>"
    # episode
    ep_file = "/data/tv/%s/S%02dE%02d.mkv" % (d["title"], it["season"], it["episode"])
    media = (f"<Media {_x(videoResolution=d['res'], videoCodec='hevc', audioCodec='eac3', audioChannels=6)}>"
             f"<Part {_x(file=ep_file)}/></Media>")
    return (f"<Video {_x(ratingKey=rk, key=f'/library/metadata/{rk}', type='episode', title=it['title'], index=it['episode'], parentIndex=it['season'], parentRatingKey=it['season_rk'], grandparentRatingKey=it['show'], grandparentTitle=d['title'], thumb=thumb, addedAt=NOW - 3600)}>{media}</Video>")


def _json_item(it) -> dict:
    rk, d = it["rk"], it["data"]
    base = dict(ratingKey=rk, key=f"/library/metadata/{rk}", thumb=f"/library/metadata/{rk}/thumb/{NOW}")
    if it["kind"] in ("movie", "show"):
        base.update(type=it["kind"] if it["kind"] == "movie" else "show", title=d["title"], year=d["year"],
                    Guid=[{"id": f"tmdb://{d['id']}"}] + ([{"id": f"tvdb://{d['tvdb']}"}] if "tvdb" in d else []),
                    Label=[{"tag": t} for t in sorted(LABELS.get(rk, ()))],
                    Image=[{"type": "coverPoster", "url": f"/library/metadata/{rk}/thumb/{NOW}"},
                           {"type": "background", "url": f"/library/metadata/{rk}/art/{NOW}"},
                           {"type": "clearLogo", "url": f"/library/metadata/{rk}/clearLogo/{NOW}"}])
    elif it["kind"] == "episode":
        base.update(type="episode", title=it["title"], index=it["episode"], parentIndex=it["season"],
                    parentRatingKey=it["season_rk"], grandparentRatingKey=it["show"])
    elif it["kind"] == "season":
        base.update(type="season", title=f"Season {it['season']}", index=it["season"], parentRatingKey=it["show"])
    elif it["kind"] == "collection":
        base.update(type="collection", title=d["title"])
    return base


def _default_image(it, slot: str) -> Path | None:
    d = it["data"]
    if it["kind"] == "episode":
        return D.art("still", f"{d['id']}-s{it['season']}e{it['episode']}") if slot == "thumb" else None
    if it["kind"] == "season":
        return D.art("season", f"{d['id']}-s{it['season']}") if slot == "thumb" else None
    return {"thumb": D.art("poster-text", str(d["id"])), "art": D.art("backdrop", str(d["id"])),
            "clearLogo": D.art("logo", str(d["id"]))}.get(slot)


class Plex(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, ctype="application/xml", code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _container(self, inner: str, **attrs):
        self._send(f"<?xml version=\"1.0\"?><MediaContainer {_x(size=inner.count('ratingKey='), **attrs)}>{inner}</MediaContainer>".encode())

    def _wants_json(self):
        return "json" in (self.headers.get("Accept") or "")

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path.rstrip("/")
        q = parse_qs(u.query)
        if p in ("", "/identity"):
            return self._container("", machineIdentifier="demo-plex-server", version="1.41.0", friendlyName="Demo Plex")
        if p == "/library/sections":
            inner = "".join(f"<Directory {_x(key=s['key'], title=s['title'], type=s['type'], agent='tv.plex.agents.movie')}><Location path=\"/data/{s['title'].lower()}\"/></Directory>" for s in SECTIONS)
            return self._container(inner)
        m = re.fullmatch(r"/library/sections/(\d+)/(all|collections)", p)
        if m:
            sec, what = m.groups()
            want_type = (q.get("type") or [""])[0]
            if what == "collections" or want_type == "18":
                its = [it for it in ITEMS.values() if it["kind"] == "collection" and it["section"] == sec]
            else:
                kinds = {"1": ["movie"], "2": ["show"], "3": ["season"], "4": ["episode"]}.get(want_type, ["movie", "show"])
                its = [it for it in ITEMS.values() if it["section"] == sec and it["kind"] in kinds]
            if self._wants_json():
                return self._send(json.dumps({"MediaContainer": {"Metadata": [_json_item(i) for i in its]}}).encode(), "application/json")
            return self._container("".join(_xml_item(i) for i in its))
        m = re.fullmatch(r"/library/(?:metadata|collections)/(\d+)(?:/(\w+))?(?:/(\d+))?", p)
        if m:
            rk, sub, _stamp = m.groups()
            it = ITEMS.get(rk)
            if not it:
                return self._send(b"", code=404)
            if sub is None:
                if self._wants_json():
                    return self._send(json.dumps({"MediaContainer": {"Metadata": [_json_item(it)]}}).encode(), "application/json")
                return self._container(_xml_item(it, detail=True))
            if sub in ("children", "items"):
                if it["kind"] == "collection":
                    kids = [ITEMS[c] for c in it["children"]]
                elif it["kind"] == "show":
                    kids = [x for x in ITEMS.values() if x["kind"] == "season" and x.get("show") == rk]
                else:
                    kids = [x for x in ITEMS.values() if x["kind"] == "episode" and x.get("season_rk") == rk]
                if self._wants_json():
                    return self._send(json.dumps({"MediaContainer": {"Metadata": [_json_item(k) for k in kids]}}).encode(), "application/json")
                return self._container("".join(_xml_item(k) for k in kids))
            if sub == "allLeaves":
                kids = sorted((x for x in ITEMS.values() if x["kind"] == "episode" and x.get("show") == rk),
                              key=lambda x: (x["season"], x["episode"]))
                if self._wants_json():
                    return self._send(json.dumps({"MediaContainer": {"Metadata": [_json_item(k) for k in kids]}}).encode(), "application/json")
                return self._container("".join(_xml_item(k) for k in kids))
            if sub in ("thumb", "art", "clearLogo", "squareArt", "backgroundSquare"):
                slot = {"backgroundSquare": "squareArt"}.get(sub, sub)
                data = UPLOADS.get((rk, slot))
                if data is None:
                    path = _default_image(it, slot)
                    if not path:
                        return self._send(b"", code=404)
                    data = path.read_bytes()
                return self._send(data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
            if sub in ("posters", "arts", "clearLogos", "squareArts"):
                slot = {"posters": "thumb", "arts": "art", "clearLogos": "clearLogo", "squareArts": "squareArt"}[sub]
                url = f"/library/metadata/{rk}/{slot}/{NOW}"
                if self._wants_json():
                    return self._send(json.dumps({"MediaContainer": {"Metadata": [{"key": url, "ratingKey": url, "selected": True, "thumb": url}]}}).encode(), "application/json")
                return self._container(f"<Photo {_x(key=url, ratingKey=url, selected=1, thumb=url)}/>")
        return self._send(b"<MediaContainer size=\"0\"/>")

    def _consume(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_POST(self):
        body = self._consume()
        u = urlparse(self.path)
        m = re.fullmatch(r"/library/(?:metadata|collections)/(\d+)/(posters|arts|clearLogos|squareArts)", u.path)
        if m and body:
            slot = {"posters": "thumb", "arts": "art", "clearLogos": "clearLogo", "squareArts": "squareArt"}[m.group(2)]
            UPLOADS[(m.group(1), slot)] = body
        self._send(b"<MediaContainer size=\"0\"/>")

    def do_PUT(self):
        self._consume()
        u = urlparse(self.path)
        q = parse_qs(u.query)
        m = re.fullmatch(r"/library/(?:sections/\d+/all|metadata/(\d+))", u.path)
        rk = (m.group(1) if m and m.group(1) else (q.get("id") or [None])[0]) if m else None
        if rk and rk in LABELS:
            for k, v in q.items():
                if k.startswith("label[") and k.endswith("].tag.tag"):
                    LABELS[rk].add(v[0])
                if k.startswith("label[].tag.tag-"):
                    for t in v[0].split(","):
                        LABELS[rk].discard(t)
        self._send(b"<MediaContainer size=\"0\"/>")

    def do_DELETE(self):
        self._send(b"<MediaContainer size=\"0\"/>")



# ---- Jellyfin model (same titles, ids "jf<plex rating key>") ----------------
JF_PORT = 8096
RADARR_PORT = 7878
SONARR_PORT = 8989
JF_LIBS = {"jf-lib-movies": ("Movies", "movies", "1"), "jf-lib-tv": ("TV Shows", "tvshows", "2")}
JF_UPLOADS: dict[tuple[str, str], bytes] = {}
_JF_TYPE = {"movie": "Movie", "show": "Series", "season": "Season", "episode": "Episode", "collection": "BoxSet"}


def _jf_item(it) -> dict:
    d, rk = it["data"], it["rk"]
    out = {"Id": "jf" + rk, "Type": _JF_TYPE[it["kind"]], "Etag": "e" + rk,
           "DateCreated": time.strftime("%Y-%m-%dT%H:%M:%S.0000000Z", time.gmtime(it.get("added", NOW))),
           "ImageTags": {"Primary": "p" + rk}, "BackdropImageTags": ["b" + rk]}
    if it["kind"] in ("movie", "show", "collection"):
        out.update(Name=d["title"], ProductionYear=d.get("year"),
                   ProviderIds={"Tmdb": str(d["id"]), **({"Tvdb": str(d["tvdb"])} if "tvdb" in d else {})})
        out["ImageTags"]["Logo"] = "l" + rk
        out["ParentId"] = "jf-lib-movies" if it["section"] == "1" else "jf-lib-tv"
    if it["kind"] == "movie":
        out["Path"] = _movie_file(d)
        out["MediaStreams"] = [{"Type": "Video", "Codec": d["codec"], "Width": 3840 if d["res"] == "4k" else 1920, "Height": 2160 if d["res"] == "4k" else 1080},
                               {"Type": "Audio", "Codec": d["audio"], "Channels": d["ch"], "Language": "eng"}]
        out["CommunityRating"] = 7.8
        out["CriticRating"] = 81
    if it["kind"] == "season":
        out.update(Name="Season %d" % it["season"], IndexNumber=it["season"], SeriesId="jf" + it["show"], ParentId="jf" + it["show"])
    if it["kind"] == "episode":
        out.update(Name=it["title"], IndexNumber=it["episode"], ParentIndexNumber=it["season"],
                   SeasonId="jf" + it["season_rk"], SeriesId="jf" + it["show"], ParentId="jf" + it["season_rk"],
                   MediaStreams=[{"Type": "Video", "Codec": "hevc", "Width": 1920, "Height": 1080}])
    return out


class Jellyfin(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path.rstrip("/")
        q = {k.lower(): v[0] for k, v in parse_qs(u.query).items()}
        low = p.lower()
        if low == "/system/info" or low == "/system/info/public":
            return self._json({"Version": "10.10.0", "ServerName": "Demo Jellyfin", "Id": "demo-jellyfin-server"})
        if low == "/library/virtualfolders":
            return self._json([{"Name": n, "CollectionType": t, "ItemId": i, "Locations": ["/data/" + n.lower()]} for i, (n, t, _) in JF_LIBS.items()])
        if low == "/items":
            its = list(ITEMS.values())
            if q.get("ids"):
                want = set(q["ids"].split(","))
                its = [i for i in its if "jf" + i["rk"] in want]
            types = q.get("includeitemtypes")
            if types:
                kinds = {v: k for k, v in _JF_TYPE.items()}
                allowed = {kinds.get(t) for t in types.split(",")}
                its = [i for i in its if i["kind"] in allowed]
            parent = q.get("parentid")
            if parent:
                if parent in JF_LIBS:
                    its = [i for i in its if i["section"] == JF_LIBS[parent][2] and i["kind"] in ("movie", "show", "collection")] if not types else [i for i in its if i["section"] == JF_LIBS[parent][2]]
                else:
                    prk = parent[2:]
                    pit = ITEMS.get(prk)
                    if pit and pit["kind"] == "collection":
                        its = [ITEMS[c] for c in pit["children"]]
                    else:
                        its = [i for i in its if i.get("show") == prk or i.get("season_rk") == prk]
            return self._json({"Items": [_jf_item(i) for i in its], "TotalRecordCount": len(its)})
        m = re.fullmatch(r"/items/jf(\d+)/images/(\w+)(?:/\d+)?", p, re.I)
        if m:
            rk, kind = m.group(1), m.group(2).lower()
            it = ITEMS.get(rk)
            if not it:
                return self._json({}, 404)
            data = JF_UPLOADS.get((rk, kind))
            if data is None:
                slot = {"primary": "thumb", "backdrop": "art", "logo": "clearLogo"}.get(kind)
                path = _default_image(it, slot) if slot else None
                if kind == "thumb" and it["kind"] in ("movie", "show"):
                    path = None
                if not path:
                    return self._json({}, 404)
                data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        return self._json({"Items": [], "TotalRecordCount": 0})

    def do_POST(self):
        import base64
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        m = re.fullmatch(r"/items/jf(\d+)/images/(\w+)", urlparse(self.path).path.rstrip("/"), re.I)
        if m and body:
            try:
                JF_UPLOADS[(m.group(1), m.group(2).lower())] = base64.b64decode(body)
            except Exception:
                pass
        self.send_response(204)
        self.end_headers()

    def do_DELETE(self):
        self.send_response(204)
        self.end_headers()

# ---- TMDb model -----------------------------------------------------------
def _tmdb_item(tmdb_id: int):
    for x in D.MOVIES:
        if x["id"] == tmdb_id:
            return "movie", x
    for x in D.SHOWS:
        if x["id"] == tmdb_id:
            return "tv", x
    for x in D.COLLECTIONS:
        if x["id"] == tmdb_id:
            return "collection", x
    return None, None


def _img(kind, key, w, h, lang="en"):
    return {"file_path": f"/{kind}-{key}.{'png' if kind == 'logo' else 'jpg'}", "width": w, "height": h,
            "iso_639_1": lang, "vote_average": 5.5, "vote_count": 3, "aspect_ratio": w / h}


def _images(tmdb_id: int):
    k = str(tmdb_id)
    return {"id": tmdb_id,
            "posters": [_img("poster", k, 1000, 1500, None), _img("poster-text", k, 1000, 1500)],
            "backdrops": [_img("backdrop", k, 1920, 1080, None), _img("thumb", k, 1920, 1080)],
            "logos": [_img("logo", k, 1200, 220)]}


class Tmdb(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p.startswith("/img/"):
            name = p.rsplit("/", 1)[-1]
            m = re.fullmatch(r"([a-z-]+?)-(\d[\d\-se]*)\.(jpg|png)", name)
            if not m:
                return self._json({}, 404)
            data = D.art(m.group(1), m.group(2)).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if m.group(3) == "png" else "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        p = re.sub(r"^/3", "", p)
        m = re.fullmatch(r"/(movie|tv|collection)/(\d+)(/.*)?", p)
        if m:
            kind, tid, rest = m.group(1), int(m.group(2)), m.group(3) or ""
            k, item = _tmdb_item(tid)
            if not item:
                return self._json({"status_code": 34, "status_message": "Not found"}, 404)
            if rest == "/images":
                return self._json(_images(tid))
            if rest == "/external_ids":
                return self._json({"id": tid, "imdb_id": f"tt99{tid}", "tvdb_id": item.get("tvdb")})
            if rest == "/watch/providers":
                return self._json({"id": tid, "results": {"US": {"flatrate": [{"provider_name": "Demo Stream", "logo_path": None}]}}})
            m2 = re.fullmatch(r"/season/(\d+)(/images)?", rest)
            if m2:
                sn = int(m2.group(1))
                if m2.group(2):
                    return self._json({"posters": [_img("season", f"{tid}-s{sn}", 1000, 1500)]})
                return self._json({"season_number": sn, "name": f"Season {sn}", "poster_path": f"/season-{tid}-s{sn}.jpg",
                                   "episodes": [{"episode_number": e, "season_number": sn,
                                                 "name": D.episode_title(D.SHOWS.index(item), sn, e),
                                                 "still_path": f"/still-{tid}-s{sn}e{e}.jpg", "air_date": D.air_date(item, sn, e),
                                                 "episode_type": D.episode_type(item, sn, e)}
                                                for e in range(1, item["episodes"] + 1)]})
            if k == "collection":
                return self._json({"id": tid, "name": item["title"], "poster_path": f"/poster-text-{tid}.jpg",
                                   "parts": [{"id": x, "title": _tmdb_item(x)[1]["title"]} for x in item["movies"]]})
            common = {"id": tid, "overview": "A made-up title for the Simposter docs.", "poster_path": f"/poster-text-{tid}.jpg",
                      "backdrop_path": f"/backdrop-{tid}.jpg", "original_language": "en", "vote_average": 7.6, "vote_count": 1200,
                      "production_companies": [{"id": 1, "name": "Lantern Bay Pictures", "logo_path": None}], "genres": [{"id": 18, "name": "Drama"}],
                      "status": "Returning Series" if k == "tv" else "Released"}
            if k == "movie":
                coll = next((c for c in D.COLLECTIONS if tid in c["movies"]), None)
                common.update(title=item["title"], original_title=item["title"], release_date=f"{item['year']}-05-01",
                              belongs_to_collection={"id": coll["id"], "name": coll["title"]} if coll else None)
            else:
                common.update(name=item["title"], original_name=item["title"], first_air_date=f"{item['year']}-03-01",
                              number_of_seasons=item["seasons"],
                              seasons=[{"season_number": s, "name": f"Season {s}", "episode_count": item["episodes"], "poster_path": f"/season-{tid}-s{s}.jpg"} for s in range(1, item["seasons"] + 1)],
                              networks=[{"id": 2, "name": "Northwind Television", "logo_path": None}])
            return self._json(common)
        if p.startswith("/search/") or p.startswith("/trending/"):
            q = (parse_qs(u.query).get("query") or [""])[0].lower()
            tv = "/tv" in p
            pool = D.SHOWS if tv else (D.COLLECTIONS if "collection" in p else D.MOVIES)
            res = [{"id": x["id"], ("name" if tv or "collection" in p else "title"): x["title"],
                    ("first_air_date" if tv else "release_date"): f"{x.get('year', 2024)}-01-01",
                    "poster_path": f"/poster-text-{x['id']}.jpg", "media_type": "tv" if tv else "movie"}
                   for x in pool if q in x["title"].lower()]
            return self._json({"page": 1, "results": res, "total_results": len(res)})
        if p.startswith("/find/"):
            return self._json({"movie_results": [], "tv_results": []})
        if p.startswith("/configuration"):
            return self._json({"images": {"base_url": TMDB_IMG + "/", "secure_base_url": TMDB_IMG + "/"}})
        return self._json({"status_code": 34}, 404)


class Arr(BaseHTTPRequestHandler):
    """Radarr and Sonarr: their tags, titles and webhooks."""
    kind = "radarr"
    hooks: list = []

    def log_message(self, *a):
        pass

    _json = Jellyfin._json

    def do_GET(self):
        p = urlparse(self.path).path.rstrip("/")
        if p == "/api/v3/system/status":
            return self._json({"appName": self.kind.capitalize(), "version": "5.0.0"})
        if p == "/api/v3/tag":
            return self._json([{"id": 1, "label": "keep-poster"}, {"id": 2, "label": "kids"}])
        if p == "/api/v3/movie":
            return self._json([{"id": i, "title": m["title"], "tmdbId": m["id"], "tags": [1] if i == 3 else []} for i, m in enumerate(D.MOVIES)])
        if p == "/api/v3/series":
            return self._json([{"id": i, "title": s["title"], "tmdbId": s["id"], "tvdbId": s["tvdb"], "tags": []} for i, s in enumerate(D.SHOWS)])
        if p == "/api/v3/notification/schema":
            return self._json([{"implementation": "Webhook", "configContract": "WebhookSettings", "onDownload": False, "onUpgrade": False,
                                "fields": [{"name": "url", "value": ""}, {"name": "method", "value": 1}]}])
        if p == "/api/v3/notification":
            return self._json(self.hooks)
        return self._json({}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        body["id"] = len(self.hooks) + 1
        self.hooks.append(body)
        self._json(body, 201)


class Radarr(Arr):
    kind, hooks = "radarr", []


class Sonarr(Arr):
    kind, hooks = "sonarr", []


def serve():
    servers = [ThreadingHTTPServer(("127.0.0.1", PLEX_PORT), Plex), ThreadingHTTPServer(("127.0.0.1", TMDB_PORT), Tmdb),
               ThreadingHTTPServer(("127.0.0.1", JF_PORT), Jellyfin),
               ThreadingHTTPServer(("127.0.0.1", RADARR_PORT), Radarr), ThreadingHTTPServer(("127.0.0.1", SONARR_PORT), Sonarr)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"Demo Plex on http://localhost:{PLEX_PORT}, demo Jellyfin on http://localhost:{JF_PORT}, demo TMDb on http://localhost:{TMDB_PORT}", flush=True)
    return servers


if __name__ == "__main__":
    serve()
    while True:
        time.sleep(3600)
