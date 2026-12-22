"""PlexClient -- wraps Simposter's existing, already-tested Plex-calling code
behind the MediaServerClient interface. Deliberately a thin delegation layer,
not a rewrite: every method either calls straight into the existing function
in config.py/scheduler.py/webhooks.py that already does this job, or (where no
generic-enough primitive existed -- list_libraries/list_items/upload_image/
download_image/test_connection) is written fresh using the exact same
plex_session/plex_headers/XML-parsing patterns those existing functions use,
since this project's own history (CLAUDE.md Quirk #17/#28) has repeatedly
found new ad-hoc `requests.get/post` calls to be a source of real bugs.

Known, deliberate limitation: this client reads url/token from the global
`settings.PLEX_URL`/`settings.PLEX_TOKEN` (via the functions it delegates to,
which were all written for a single-Plex-server world), not from the
server_id-specific url/token passed to __init__. It therefore only correctly
represents the one globally-configured Plex server -- matching every real
install today, exactly one Plex server. Genuinely supporting a second,
independently-configured Plex server would additionally require threading
url/token through every one of those underlying functions, which is separate,
larger work not yet needed. See CLAUDE.md Quirk #58.
"""
import xml.etree.ElementTree as ET
from typing import Any, List, Optional

from ..config import (
    settings,
    plex_headers,
    plex_session,
    logger,
    get_plex_media_info,
    get_movie_tmdb_id,
    get_media_folder_name,
    plex_remove_label,
    plex_add_label,
    extract_tmdb_id_from_metadata,
)
from .base import ImageType, Library, MediaItem, MediaItemMetadata, MediaServerClient

_UPLOAD_ENDPOINT = {
    ImageType.POSTER: "posters",
    ImageType.BACKDROP: "arts",
    ImageType.SQUARE_ART: "squareArts",
    # LOGO deliberately excluded -- always /library/metadata/{id}/clearLogos,
    # never collection-routed, matching plexsend.py's existing behavior exactly.
}

_DIRECT_DOWNLOAD_ENDPOINT = {
    ImageType.POSTER: "thumb",
    ImageType.BACKDROP: "art",
    ImageType.SQUARE_ART: "squareArt",
    ImageType.LOGO: None,  # no single direct endpoint -- falls through to the Image[] lookup below
}


def _media_segment(is_collection: bool) -> str:
    return "collections" if is_collection else "metadata"


class PlexClient(MediaServerClient):
    def __init__(self, server_id: str, url: Optional[str] = None, token: Optional[str] = None):
        self.server_id = server_id
        # Stored for completeness/future use (e.g. a second Plex server), but
        # not yet what the delegated-to functions actually read from -- see
        # this module's docstring.
        self.url = url or settings.PLEX_URL
        self.token = token or settings.PLEX_TOKEN

    def test_connection(self) -> bool:
        try:
            r = plex_session.get(
                f"{settings.PLEX_URL}/identity",
                headers=plex_headers(),
                timeout=8,
            )
            return r.ok
        except Exception as e:
            logger.debug("[PLEX_CLIENT:%s] test_connection failed: %s", self.server_id, e)
            return False

    def list_libraries(self) -> List[Library]:
        try:
            r = plex_session.get(f"{settings.PLEX_URL}/library/sections", headers=plex_headers(), timeout=8)
            r.raise_for_status()
            root = ET.fromstring(r.text)
        except Exception as e:
            logger.warning("[PLEX_CLIENT:%s] list_libraries failed: %s", self.server_id, e)
            return []

        out: List[Library] = []
        for directory in root.findall(".//Directory"):
            lib_type = directory.get("type")
            # Plex's own XML says "show", but every other MediaServerClient
            # method in this app (list_items, find_item_by_external_id) takes
            # a "movie"|"tv" media_type -- normalize here so Library.media_type
            # matches that same convention instead of leaking Plex's raw value.
            media_type = {"movie": "movie", "show": "tv"}.get(lib_type)
            if not media_type:
                continue
            out.append(Library(id=directory.get("key"), name=directory.get("title") or "", media_type=media_type))
        return out

    def list_items(self, library_id: str, media_type: str) -> List[MediaItem]:
        type_param = "1" if media_type == "movie" else "2"
        try:
            url = f"{settings.PLEX_URL}/library/sections/{library_id}/all?type={type_param}"
            r = plex_session.get(url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.text)
        except Exception as e:
            logger.warning("[PLEX_CLIENT:%s] list_items failed for library=%s: %s", self.server_id, library_id, e)
            return []

        tag = "Video" if media_type == "movie" else "Directory"
        out: List[MediaItem] = []
        for el in root.findall(f".//{tag}"):
            rating_key = el.get("ratingKey")
            if not rating_key:
                continue
            year = el.get("year")
            added_at = el.get("addedAt")
            out.append(MediaItem(
                id=rating_key,
                title=el.get("title") or "",
                year=int(year) if year and year.isdigit() else None,
                added_at=int(added_at) if added_at and added_at.isdigit() else None,
                library_id=library_id,
            ))
        return out

    def get_item_metadata(self, item_id: str) -> MediaItemMetadata:
        info = get_plex_media_info(item_id) or {}
        tmdb_id = get_movie_tmdb_id(item_id)
        return MediaItemMetadata(
            tmdb_id=tmdb_id,
            video_resolution=info.get("video_resolution"),
            video_codec=info.get("video_codec"),
            audio_codec=info.get("audio_codec"),
            audio_channels=info.get("audio_channels"),
            audio_language=info.get("audio_language"),
            edition=info.get("edition"),
        )

    def item_exists(self, item_id: str) -> Optional[bool]:
        try:
            r = plex_session.get(
                f"{settings.PLEX_URL}/library/metadata/{item_id}",
                headers=plex_headers(),
                timeout=6,
            )
            if r.status_code == 404:
                return False
            if r.status_code == 200:
                return True
            return None
        except Exception:
            return None

    def upload_image(self, item_id: str, image_type: ImageType, image_bytes: bytes,
                      content_type: str, is_collection: bool = False) -> None:
        if image_type == ImageType.LOGO:
            url = f"{settings.PLEX_URL}/library/metadata/{item_id}/clearLogos"
        else:
            if image_type not in _UPLOAD_ENDPOINT:
                raise NotImplementedError(f"Plex has no {image_type.value} image slot")
            endpoint = _UPLOAD_ENDPOINT[image_type]
            url = f"{settings.PLEX_URL}/library/{_media_segment(is_collection)}/{item_id}/{endpoint}"

        headers = {"X-Plex-Token": settings.PLEX_TOKEN, "Content-Type": content_type}
        r = plex_session.post(url, headers=headers, data=image_bytes, timeout=20)
        r.raise_for_status()

        # One readable line per upload, like JellyfinClient's. Overlay Refresh,
        # Media Mirror and linked-server syncs upload through here and wrote no
        # log line for Plex at all, so their Plex sends were invisible.
        title = None
        try:
            from .. import database as db
            title, year = db.get_title_for_rating_key(str(item_id))
            if title and year:
                title = f"{title} ({year})"
        except Exception:
            pass
        from .registry import get_server_label
        logger.info(
            "[PLEX] Sent %s to %s: %s (%.1f MB, item %s, HTTP %s)",
            image_type.value.replace("_", " "), get_server_label(self.server_id),
            title or "untitled item", len(image_bytes) / 1048576, item_id, r.status_code,
        )

        _record_art_sent(self.server_id, item_id, image_type, image_bytes)

    def download_image(self, item_id: str, image_type: ImageType) -> Optional[bytes]:
        direct_endpoint = _DIRECT_DOWNLOAD_ENDPOINT.get(image_type)
        if direct_endpoint:
            try:
                r = plex_session.get(
                    f"{settings.PLEX_URL}/library/metadata/{item_id}/{direct_endpoint}",
                    headers=plex_headers(), timeout=10,
                )
                if r.status_code == 200 and r.content:
                    return r.content
            except Exception as e:
                logger.debug("[PLEX_CLIENT:%s] direct download failed for %s/%s: %s", self.server_id, item_id, image_type.value, e)

        try:
            return self._image_from_list(item_id, image_type)
        except Exception as e:
            logger.debug("[PLEX_CLIENT:%s] Image[] fallback download failed for %s/%s: %s", self.server_id, item_id, image_type.value, e)
            return None

    def _image_from_list(self, item_id: str, image_type: ImageType) -> Optional[bytes]:
        """The image named in the metadata Image[] array: the only place for
        clearLogo, a second chance for the others (same convention as
        make_art_cache()). None when it isn't there; raises when it couldn't be read."""
        plex_type = {ImageType.LOGO: "clearLogo", ImageType.BACKDROP: "art", ImageType.SQUARE_ART: "backgroundSquare"}.get(image_type)
        if not plex_type:
            return None
        json_headers = {**plex_headers(), "Accept": "application/json"}
        r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{item_id}", headers=json_headers, timeout=8)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise RuntimeError(f"Plex answered {r.status_code}")
        data = r.json()
        images = data.get("MediaContainer", {}).get("Image", [])
        if not images:
            for m in data.get("MediaContainer", {}).get("Metadata", []):
                images = m.get("Image", [])
                if images:
                    break
        asset_url = next((img.get("url") for img in images if img.get("type") == plex_type), None)
        if not asset_url:
            return None
        if asset_url.startswith("/"):
            asset_url = f"{settings.PLEX_URL}{asset_url}"
        asset_r = plex_session.get(asset_url, headers=plex_headers(), timeout=10)
        if asset_r.status_code == 404:
            return None
        if asset_r.status_code != 200:
            raise RuntimeError(f"Plex answered {asset_r.status_code}")
        return asset_r.content or None

    def read_image(self, item_id: str, image_type: ImageType) -> Optional[bytes]:
        direct_endpoint = _DIRECT_DOWNLOAD_ENDPOINT.get(image_type)
        if direct_endpoint:
            r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{item_id}/{direct_endpoint}",
                                 headers=plex_headers(), timeout=10)
            if r.status_code == 200 and r.content:
                return r.content
            if r.status_code not in (200, 404):
                raise RuntimeError(f"Plex answered {r.status_code}")
        return self._image_from_list(item_id, image_type)

    def remove_label(self, item_id: str, label: str, content_type: Optional[str] = None) -> bool:
        # plex_remove_label() is fire-and-forget internally (logs, doesn't return
        # a success signal) -- existing call sites already treat it this way, so
        # this wrapper does too rather than fabricating a status this function
        # was never designed to report.
        plex_remove_label(item_id, label, content_type=content_type)
        return True

    def add_label(self, item_id: str, label: str) -> bool:
        plex_add_label(item_id, label)
        return True

    def find_item_by_external_id(self, tmdb_id: Optional[Any], tvdb_id: Optional[Any],
                                  media_type: str, library_id: Optional[str] = None) -> Optional[str]:
        try:
            if media_type == "movie" and tmdb_id:
                guid_targets = {f"tmdb://{tmdb_id}"}
                item_tag = "Video"
                section_type = "movie"
            elif media_type == "tv" and (tvdb_id or tmdb_id):
                # TVDB or TMDb: Plex stops using TheTVDB on Dec 3, 2026, so
                # shows it matches after that may have no tvdb:// id.
                guid_targets = {f"{k}://{v}" for k, v in (("tvdb", tvdb_id), ("tmdb", tmdb_id)) if v}
                item_tag = "Directory"
                section_type = "show"
            else:
                return None

            if library_id:
                # Same real bug this method's docstring (base.py) describes --
                # scope to the known-linked section directly rather than
                # searching every movie/show library on the server, which
                # can resolve to the wrong same-tmdb_id item when the title
                # exists in more than one Plex library.
                lib_keys = [str(library_id)]
            else:
                sections_r = plex_session.get(f"{settings.PLEX_URL}/library/sections", headers=plex_headers(), timeout=10)
                sections_r.raise_for_status()
                sections_root = ET.fromstring(sections_r.content)
                lib_keys = [sec.get("key") for sec in sections_root.findall(f".//Directory[@type='{section_type}']")]

            for lib_key in lib_keys:
                url = f"{settings.PLEX_URL}/library/sections/{lib_key}/all?includeGuids=1"
                r = plex_session.get(url, headers=plex_headers(), timeout=10)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                for el in root.findall(f".//{item_tag}"):
                    rating_key = el.get("ratingKey")
                    for guid in el.findall("Guid"):
                        if guid.get("id", "") in guid_targets:
                            return rating_key
            return None
        except Exception as e:
            logger.error("[PLEX_CLIENT:%s] find_item_by_external_id failed (tmdb=%s tvdb=%s): %s", self.server_id, tmdb_id, tvdb_id, e)
            return None

    def get_folder_name(self, item_id: str, is_tv: bool = False) -> Optional[str]:
        return get_media_folder_name(item_id, is_tv)

    def list_episodes(self, series_item_id: str) -> List[dict]:
        """Every episode of a show: [{key, season, episode, title, stamp,
        season_key}] (v1.9.24, title cards). One /allLeaves request; an
        episode's thumb is its title card. Raises on a failed request."""
        r = plex_session.get(f"{settings.PLEX_URL}/library/metadata/{series_item_id}/allLeaves",
                             headers={**plex_headers(), "Accept": "application/json"}, timeout=20)
        r.raise_for_status()
        out = []
        for m in (r.json().get("MediaContainer") or {}).get("Metadata") or []:
            try:
                # thumb is /library/metadata/<id>/thumb/<timestamp>: the
                # timestamp moves when the image changes (the change stamp).
                out.append({"key": str(m["ratingKey"]), "season": int(m.get("parentIndex")),
                            "episode": int(m.get("index")), "title": m.get("title") or "",
                            "stamp": m.get("thumb") or None,
                            "season_key": str(m["parentRatingKey"]) if m.get("parentRatingKey") else None})
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def find_season_by_index(self, series_item_id: str, season_index: int) -> Optional[str]:
        # Mirrors the exact /children XML-parsing pattern already established
        # in batch.py's own season-enumeration code (_render_all_tv_seasons())
        # -- <Directory index="N" ratingKey="..."> per season, index matching
        # Simposter's own season_index convention already (0 = Specials).
        # Not currently reachable from any real caller (both real
        # find_item_by_external_id() callers deliberately exclude Plex as a
        # sync *target*, since Plex already has its own direct send path) --
        # added purely for interface parity, matching find_item_by_external_id's
        # own library_id-parity precedent.
        try:
            url = f"{settings.PLEX_URL}/library/metadata/{series_item_id}/children"
            r = plex_session.get(url, headers=plex_headers(), timeout=10)
            r.raise_for_status()
            root = ET.fromstring(r.text)
            for directory in root.findall(".//Directory"):
                if int(directory.get("index", -1)) == season_index:
                    return directory.get("ratingKey")
            return None
        except Exception as e:
            logger.error("[PLEX_CLIENT:%s] find_season_by_index failed (series=%s season=%s): %s",
                         self.server_id, series_item_id, season_index, e)
            return None


def _record_art_sent(server_id, item_id, image_type, image_bytes) -> None:
    """Logos/backdrops: remember what was sent for drift detection
    (poster_drift.py; posters are recorded by their own send paths)."""
    asset = {ImageType.LOGO: "logo", ImageType.BACKDROP: "backdrop"}.get(image_type)
    if not asset:
        return
    try:
        from ..poster_drift import record_sent
        record_sent(server_id, item_id, image_bytes, asset)
    except Exception:
        pass
