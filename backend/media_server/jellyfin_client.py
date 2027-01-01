"""JellyfinClient -- also serves Emby via the is_emby flag (they share ~95% of
the same API, see the plan doc sec5.3/sec2.4).

Everything cited below to a confidence level is from
ai_repo/simposter/jellyfin-upgrade-plan.md sec5/sec6, based on this project's
own research into Jellyfin/Emby's real API behavior. Where that research
never exercised something (a case this app hits that the research didn't
cover -- see the plan doc), this file says so explicitly rather than
presenting a guess as confirmed. See CLAUDE.md Quirk #59.
"""
import time
import os
import re
from datetime import datetime, timezone
from typing import Any, List, Optional

import requests

from ..config import logger
from .base import ImageType, Library, ListingFailed, MediaItem, MediaItemMetadata, MediaServerClient


def _name_key(name: Any) -> str:
    """A title for comparing: lower case, letters and digits only."""
    return "".join(ch for ch in str(name or "").casefold() if ch.isalnum())


def provider_id(provider_ids: Optional[dict], name: str) -> Optional[str]:
    """One id from an item's ProviderIds, matched without regard to case
    (v2.1.15). Jellyfin's own TMDb plugin writes "Tmdb", but other metadata
    plugins and older servers write "tmdb" or "TMDb"; the exact-case lookup
    missed those, so an identified movie was cached with no TMDb id. Blank
    values count as missing."""
    if not provider_ids:
        return None
    want = name.lower()
    for key, value in provider_ids.items():
        if str(key).lower() == want and value not in (None, "") and str(value).strip():
            return str(value).strip()
    return None


def _parse_jellyfin_datetime(value: Optional[str]) -> Optional[int]:
    """Jellyfin's `DateCreated` is an ISO 8601 string with .NET-style
    variable-precision fractional seconds and a trailing 'Z'
    (e.g. "2026-06-29T22:27:37.1150226Z", sometimes 6 digits, sometimes 7)
    -- Python's datetime.fromisoformat() doesn't accept more than 6 fractional
    digits, so it's truncated/padded to microseconds first. `MediaItem.added_at`
    is meant to hold Unix epoch seconds throughout this app (matching Plex's
    own `addedAt` XML attribute, and schemas.py's Movie.addedAt: Optional[int])
    -- converted here so every downstream consumer (DB storage, the API
    response model) never has to know Jellyfin's date format exists. Never
    raises -- an unparseable value returns None. A second, independent
    defensive coercion also exists at the DB-read side (database.py's
    _coerce_added_at()) for any row written before this fix, or by any future
    server type that isn't as careful."""
    if not value:
        return None
    try:
        s = value.rstrip("Z")
        if "." in s:
            main, frac = s.split(".", 1)
            s = f"{main}.{(frac + '000000')[:6]}"
        dt = datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except (ValueError, TypeError):
        return None

# Confirmed: Primary/Backdrop are both real, working image types. Logo is
# NOT independently confirmed by this research (no prior source ever sent
# one to Jellyfin, always compositing logos locally instead) -- included
# because Jellyfin's API is documented to support a Logo image type and
# this app has a genuine standalone clearlogo pipeline that needs it, but
# this specific mapping needs real-instance verification (plan doc sec13 Q6).
_UPLOAD_IMAGE_TYPE = {
    ImageType.POSTER: "Primary",
    ImageType.BACKDROP: "Backdrop",
    ImageType.LOGO: "Logo",
    ImageType.THUMB_ART: "Thumb",
    # SQUARE_ART deliberately absent -- no confirmed Jellyfin/Emby equivalent
    # exists (plan doc sec13 Q1). upload_image() raises explicitly rather than
    # guessing at an image type name.
}


class JellyfinClient(MediaServerClient):
    def __init__(self, server_id: str, url: str, api_key: str, is_emby: bool = False):
        self.server_id = server_id
        self.is_emby = is_emby
        self.api_key = api_key
        self.url = self._normalize_url(url, is_emby)

    @staticmethod
    def _normalize_url(url: str, is_emby: bool) -> str:
        url = (url or "").rstrip("/")
        if is_emby and url and not url.endswith("/emby"):
            # Auto-corrects a bare Emby host missing the required /emby
            # suffix (plan doc sec5.3) -- a simplified version of the more
            # specific bare-IP/localhost regex this was reasoned from, since
            # this is a convenience default, not a hard
            # requirement (a reverse-proxied Emby URL that legitimately
            # doesn't want /emby appended can just be entered with a
            # trailing path already, since this only appends when missing).
            if re.match(r"^https?://[^/]+$", url):
                url = f"{url}/emby"
                logger.info("[JELLYFIN_CLIENT] Auto-appended /emby to a bare Emby host URL: %s", url)
        return url

    def _headers(self) -> dict:
        # Confirmed identical for Jellyfin and Emby (plan doc sec5.1).
        return {"Authorization": f'MediaBrowser Token="{self.api_key}"'}

    def test_connection(self) -> bool:
        # GET /System/Info, success = non-empty version field, 401 = bad key.
        # Confirmed against real behavior for both Jellyfin and Emby.
        try:
            r = requests.get(f"{self.url}/System/Info", headers=self._headers(), timeout=8)
            if r.status_code == 401:
                return False
            data = r.json()
            return bool(data.get("Version") or data.get("version"))
        except Exception as e:
            logger.debug("[JELLYFIN_CLIENT:%s] test_connection failed: %s", self.server_id, e)
            return False

    def list_libraries(self) -> List[Library]:
        # GET /Library/VirtualFolders. Confirmed.
        try:
            r = requests.get(f"{self.url}/Library/VirtualFolders", headers=self._headers(), timeout=10)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.warning("[JELLYFIN_CLIENT:%s] list_libraries failed: %s", self.server_id, e)
            return []

        out: List[Library] = []
        for entry in data:
            media_type = {"movies": "movie", "tvshows": "tv"}.get(entry.get("CollectionType"))
            if not media_type:
                continue
            item_id = entry.get("ItemId")
            if not item_id:
                continue
            out.append(Library(id=item_id, name=entry.get("Name") or "", media_type=media_type))
        return out

    def list_items(self, library_id: str, media_type: str) -> List[MediaItem]:
        # Bulk GET /Items?ParentId=...&Recursive=true&Fields=...&IncludeItemTypes=...
        # Confirmed -- the primary listing mechanism, with no per-item detail
        # fetch needed; everything (including ProviderIds) comes from this
        # one bulk response.
        item_type = "Movie" if media_type == "movie" else "Series"
        params = {
            "ParentId": library_id,
            "Recursive": "true",
            "IncludeItemTypes": item_type,
            # Etag = MD5 of the item's DateLastSaved (BaseItem.GetEtag() in
            # Jellyfin's source); it changes whenever the server saves the item.
            # ProductionYear, CommunityRating, CriticRating and IndexNumber are always
            # returned; they aren't Jellyfin ItemFields names, so they aren't asked for.
            "Fields": "ProviderIds,Path,DateCreated,Etag",
            "CollapseBoxSetItems": "false",
        }
        try:
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=30)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.warning("[JELLYFIN_CLIENT:%s] list_items failed for library=%s: %s", self.server_id, library_id, e)
            raise ListingFailed("the server didn't answer") from e

        out: List[MediaItem] = []
        for item in data.get("Items", []):
            item_id = item.get("Id")
            if not item_id:
                continue
            provider_ids = item.get("ProviderIds") or {}
            from ..server_ratings import from_jellyfin_item
            audience, critic = from_jellyfin_item(item)
            out.append(MediaItem(
                id=item_id,
                title=item.get("Name") or "",
                year=item.get("ProductionYear"),
                tmdb_id=provider_id(provider_ids, "Tmdb"),
                tvdb_id=provider_id(provider_ids, "Tvdb"),
                imdb_id=provider_id(provider_ids, "Imdb"),
                added_at=_parse_jellyfin_datetime(item.get("DateCreated")),
                library_id=library_id,
                file_path=item.get("Path"),
                image_version=(item.get("ImageTags") or {}).get("Primary"),
                logo_version=(item.get("ImageTags") or {}).get("Logo"),
                backdrop_version=((item.get("BackdropImageTags") or [None])[0]),
                etag=item.get("Etag") or None,
                audience_rating=audience,
                critic_rating=critic,
            ))
        return out

    def list_collections(self, library_id: Optional[str] = None) -> List[dict]:
        """Bulk GET /Items?IncludeItemTypes=BoxSet -- the same confirmed /Items
        endpoint shape every other listing method on this client already uses
        (list_items(), list_seasons(), find_season_by_index()), just a
        different IncludeItemTypes filter value. Jellyfin's own "Collection"
        concept is a BoxSet item type (list_items() already references this
        exact type name via its CollapseBoxSetItems=false param, confirming
        BoxSet is a real, queryable item type on this API, not a guess).
        ParentId (library_id) is optional -- a BoxSet isn't necessarily scoped
        to one library the way a Plex collection is, but scoping to one when
        given keeps this consistent with every other per-library listing call
        in this app. Returns the same {key, title, year, addedAt, poster,
        library_id} shape _get_plex_collections() (movies.py) already
        produces, so api_collections() needs no shape-translation step --
        poster is always None here (no per-item fetch is made; the caller
        resolves a real cached poster URL the same way the Plex path does,
        via the generic /api/movie/{key}/poster?meta=1 fallback already built
        for exactly this -- Quirk #65)."""
        params = {
            "IncludeItemTypes": "BoxSet",
            "Recursive": "true",
            "Fields": "DateCreated",
        }
        if library_id:
            params["ParentId"] = library_id
        try:
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=15)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.warning("[JELLYFIN_CLIENT:%s] list_collections failed: %s", self.server_id, e)
            raise ListingFailed("the server didn't answer") from e

        out: List[dict] = []
        for item in data.get("Items", []):
            item_id = item.get("Id")
            if not item_id:
                continue
            out.append({
                "key": item_id,
                "title": item.get("Name") or "",
                "year": None,
                "addedAt": _parse_jellyfin_datetime(item.get("DateCreated")),
                "poster": None,
                "library_id": library_id or "",
                "image_version": (item.get("ImageTags") or {}).get("Primary"),
            })
        return out

    def list_collection_members(self, collection_item_id: str) -> List[dict]:
        """Movies belonging to a BoxSet -- same confirmed /Items?ParentId=...
        pattern every other per-container listing method on this client uses
        (list_items(), list_seasons()), just targeting a BoxSet's own item id
        as the ParentId instead of a library id. Mirrors movies.py's
        api_collection_movies() output shape ({key, title, year}) so that
        endpoint needs no shape-translation step for the Jellyfin branch."""
        params = {
            "ParentId": collection_item_id,
            "IncludeItemTypes": "Movie,Series",  # a collection can hold shows too
            "Recursive": "true",
        }
        try:
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=15)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.warning("[JELLYFIN_CLIENT:%s] list_collection_members failed for %s: %s", self.server_id, collection_item_id, e)
            return []

        out: List[dict] = []
        for item in data.get("Items", []):
            item_id = item.get("Id")
            title = item.get("Name") or ""
            if not item_id or not title:
                continue
            out.append({"key": item_id, "title": title, "year": item.get("ProductionYear")})
        return out

    def _fetch_items_by_ids(self, item_ids: List[str], fields: str = "ProviderIds,Path,MediaStreams,Tags") -> List[dict]:
        """Shared helper for get_item_metadata()/item_exists() -- deliberately
        reuses the *confirmed* bulk /Items endpoint (via the Ids filter)
        rather than a singular GET /Items/{id}, which this project's own
        research never exercised (see this file's module docstring). Not yet
        verified against a real Jellyfin instance -- this is the first thing
        worth checking."""
        if not item_ids:
            return []
        try:
            params = {"Ids": ",".join(item_ids), "Fields": fields}
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=10)
            r.raise_for_status()
            return r.json().get("Items", [])
        except Exception as e:
            logger.debug("[JELLYFIN_CLIENT:%s] _fetch_items_by_ids failed for %s: %s", self.server_id, item_ids, e)
            return []

    def get_item_metadata(self, item_id: str) -> MediaItemMetadata:
        items = self._fetch_items_by_ids([item_id])
        if not items:
            return MediaItemMetadata()
        item = items[0]
        provider_ids = item.get("ProviderIds") or {}

        # Resolution/HDR: confirmed field names differ between Jellyfin and
        # Emby (plan doc sec5.3) -- Width/Height always present; HDR type is
        # VideoRangeType (Jellyfin) vs. ExtendedVideoSubTypeDescription/
        # ExtendedVideoType (Emby).
        video_resolution = None
        video_codec = None
        # Audio codec/channels/language: not independently confirmed by this
        # project's research (plan doc sec8/sec13 Q2) -- reasoned instead
        # from Jellyfin's own documented MediaStream schema (Codec/
        # Channels/Language are standard, stable field names on any Audio-type
        # stream entry, part of the public Jellyfin OpenAPI spec, not a guess
        # in the same category as an unconfirmed REST endpoint). Worth
        # confirming against a real scan's results, same as every other
        # not-yet-live-verified piece of this client. `edition`/`studio` are
        # still left None -- Jellyfin has no equivalent concept to Plex's
        # editionTitle at all, not just an unconfirmed field name.
        audio_codec = None
        audio_channels = None
        audio_language = None
        for stream in item.get("MediaStreams") or []:
            stream_type = stream.get("Type")
            if stream_type == "Video" and video_resolution is None:
                # Width is on the video stream; the item-level Width is only
                # returned when requested, so check the stream first.
                w = stream.get("Width") or item.get("Width")
                video_resolution = self._classify_resolution(w) if w else None
                video_codec = (stream.get("Codec") or "").lower() or None
            elif stream_type == "Audio" and audio_codec is None:
                audio_codec = (stream.get("Codec") or "").lower() or None
                channels = stream.get("Channels")
                audio_channels = str(channels) if channels else None
                audio_language = self._normalize_language(stream.get("Language"))

        return MediaItemMetadata(
            tmdb_id=provider_id(provider_ids, "Tmdb"),
            tvdb_id=provider_id(provider_ids, "Tvdb"),
            imdb_id=provider_id(provider_ids, "Imdb"),
            video_resolution=video_resolution,
            video_codec=video_codec,
            audio_codec=audio_codec,
            audio_channels=audio_channels,
            audio_language=audio_language,
            labels=list(item.get("Tags") or []),
        )

    @staticmethod
    def _classify_resolution(width: Optional[int]) -> Optional[str]:
        # Width-threshold classification (plan doc sec8). Values use Plex's
        # videoResolution vocabulary ("4k", "1080", "720", "sd"), because the
        # Overlay Manager's per-value badge settings are keyed on those; a
        # Jellyfin "1080p" never matched a badge set up for "1080".
        if not width:
            return None
        if width >= 7000:
            return "8k"
        if width >= 3800:
            return "4k"
        if width >= 2500:
            return "1440"
        if width >= 1800:
            return "1080"
        if width >= 1200:
            return "720"
        return "sd"

    # Jellyfin/Emby report a stream's language as a 3-letter ISO 639-2 code
    # ("eng"); Plex (and the Overlay Manager's per-value badges) use the
    # 2-letter code ("en"). Common languages only; anything else is kept as is.
    _LANGUAGE_3_TO_2 = {
        "eng": "en", "spa": "es", "fre": "fr", "fra": "fr", "ger": "de", "deu": "de",
        "jpn": "ja", "kor": "ko", "chi": "zh", "zho": "zh", "ita": "it", "por": "pt",
        "rus": "ru", "dut": "nl", "nld": "nl", "swe": "sv", "nor": "no", "nob": "nb",
        "nno": "nn", "dan": "da", "fin": "fi", "pol": "pl", "tur": "tr", "ara": "ar",
        "hin": "hi", "heb": "he", "gre": "el", "ell": "el", "cze": "cs", "ces": "cs",
        "hun": "hu", "rum": "ro", "ron": "ro", "tha": "th", "vie": "vi", "ind": "id",
        "ukr": "uk", "per": "fa", "fas": "fa", "may": "ms", "msa": "ms", "tam": "ta",
        "tel": "te", "ice": "is", "isl": "is", "bul": "bg", "hrv": "hr", "srp": "sr",
        "slo": "sk", "slk": "sk", "slv": "sl", "cat": "ca", "fil": "tl", "tgl": "tl",
    }

    @classmethod
    def _normalize_language(cls, code: Optional[str]) -> Optional[str]:
        if not code:
            return None
        code = str(code).strip().lower()
        if code in ("und", "unknown", ""):
            return None
        return cls._LANGUAGE_3_TO_2.get(code, code)

    def item_exists(self, item_id: str) -> Optional[bool]:
        # Same not-directly-confirmed caveat as get_item_metadata. Doesn't use
        # _fetch_items_by_ids(), which turns any error into "no items": a network
        # error must be "unknown" (None), never "deleted" (False), or the retry
        # queue drops the item (it removes items whose source is gone).
        try:
            r = requests.get(f"{self.url}/Items", headers=self._headers(),
                             params={"Ids": item_id, "Fields": ""}, timeout=10)
            if r.status_code != 200:
                return None
            return len(r.json().get("Items", [])) > 0
        except Exception:
            return None

    def upload_image(self, item_id: str, image_type: ImageType, image_bytes: bytes,
                      content_type: str, is_collection: bool = False) -> None:
        started = time.monotonic()
        # is_collection is accepted for interface parity with PlexClient but
        # unused here -- Jellyfin BoxSet (collection) support is out of scope
        # for this phase entirely (plan doc sec9, no confirmed pattern exists).
        if image_type == ImageType.SQUARE_ART:
            raise NotImplementedError(
                "Jellyfin/Emby has no confirmed Square Art image type -- see "
                "jellyfin-upgrade-plan.md sec13 Q1. Verify against a real "
                "instance before implementing this."
            )
        jellyfin_image_type = _UPLOAD_IMAGE_TYPE[image_type]

        # Backdrop is a list, unlike every other image here: a new one goes to
        # its end. So count the old ones now and clear them AFTER the upload
        # (v2.3): before, a failed upload left the title without its backdrop,
        # and on a title with several the new one stayed hidden behind the rest.
        old_backdrops = self._backdrop_count(item_id) if image_type == ImageType.BACKDROP else 0

        import base64
        payload = base64.b64encode(image_bytes)
        headers = {**self._headers(), "Content-Type": content_type}
        # Confirmed: base64 body, NOT multipart/binary, NOT a JSON wrapper.
        # Note the lowercase "items" here -- this is the exact casing
        # confirmed to work for the upload endpoint specifically (unlike the
        # capitalized "/Items" used for listing/search above); reproduced
        # as-is rather than "cleaned up", since API routing can be
        # case-sensitive.
        url = f"{self.url}/items/{item_id}/images/{jellyfin_image_type}/"
        # A poster upload is a multi-MB body that Jellyfin processes before
        # answering, and a batch sends several at once, so allow 60s for the
        # reply and try once more on a timeout or dropped connection. Posting
        # the same image again just replaces it, so a retry is safe.
        for attempt in (1, 2):
            try:
                r = requests.post(url, headers=headers, data=payload, timeout=(10, 60))
                break
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                if attempt == 2:
                    raise
                logger.info("[JELLYFIN_CLIENT:%s] %s upload for item=%s didn't finish (%s); retrying in 3s",
                            self.server_id, jellyfin_image_type, item_id, e)
                time.sleep(3)
        r.raise_for_status()
        if old_backdrops:
            self._clear_old_backdrops(item_id, old_backdrops)
        # A 2xx here only proves Jellyfin ACCEPTED the request -- it's never
        # been confirmed (against a real server) that this also proves the
        # image was actually stored. Logged at info level specifically so a
        # real "200 but nothing actually changed" case (as opposed to a
        # genuine upload failure, which raise_for_status() above already
        # catches) has something to compare against in the logs -- payload
        # size in particular, since a large poster upload silently not
        # applying while a small logo upload does is the first real report
        # of this class of bug.
        # One readable line per upload: what, which item (by title when the
        # scan cache knows it), where, and how big (the image itself, not the
        # base64 body).
        from .registry import get_server_label
        from .. import log_labels
        kind = {"Primary": "poster", "Logo": "logo", "Backdrop": "backdrop", "Thumb": "thumb art"}.get(jellyfin_image_type, jellyfin_image_type)
        logger.info(
            "[%s] Sent %s to %s: %s (%.1f MB, item %s, HTTP %s) in %s",
            "EMBY" if self.is_emby else "JELLYFIN", kind, get_server_label(self.server_id),
            log_labels.name_for(item_id), len(image_bytes) / 1048576, item_id, r.status_code,
            log_labels.took(started),
        )

        _record_art_sent(self.server_id, item_id, image_type, image_bytes)

    def _backdrop_count(self, item_id: str) -> int:
        """How many backdrops the title has; 0 when the server doesn't say."""
        try:
            r = requests.get(f"{self.url}/Items/{item_id}/Images", headers=self._headers(), timeout=15)
            r.raise_for_status()
            return sum(1 for i in r.json() or [] if i.get("ImageType") == "Backdrop")
        except Exception as e:
            logger.debug("[JELLYFIN_CLIENT:%s] Couldn't count backdrops of %s: %s", self.server_id, item_id, e)
            return 0

    def _replaces_all_backdrops(self) -> bool:
        try:
            from .. import database as db
            for s in (db.get_ui_settings() or {}).get("mediaServers") or []:
                if s.get("id") == self.server_id:
                    return s.get("replaceAllBackdrops") is not False
        except Exception:
            pass
        return True

    def _clear_old_backdrops(self, item_id: str, old: int) -> None:
        """Make the backdrop just sent (the last one) the first. Only when the
        server really holds one more than before. Never raises: the new
        backdrop is on the server either way."""
        base = f"{self.url}/Items/{item_id}/Images/Backdrop"
        try:
            if self._backdrop_count(item_id) != old + 1:
                logger.debug("[JELLYFIN_CLIENT:%s] %s: old backdrops left alone (unexpected count)", self.server_id, item_id)
                return
            if self._replaces_all_backdrops():
                gone = [0] * old               # the list closes up after each one
            else:
                # Swap the new one with the first, then drop that old first one.
                r = requests.post(f"{base}/{old}/Index", params={"newIndex": 0}, headers=self._headers(), timeout=15)
                r.raise_for_status()
                gone = [old]
            for index in gone:
                r = requests.delete(f"{base}/{index}", headers=self._headers(), timeout=15)
                r.raise_for_status()
        except Exception as e:
            logger.warning("[JELLYFIN_CLIENT:%s] Couldn't clear the old backdrops of %s: %s", self.server_id, item_id, e)

    def download_image(self, item_id: str, image_type: ImageType) -> Optional[bytes]:
        if image_type == ImageType.SQUARE_ART:
            return None
        jellyfin_image_type = _UPLOAD_IMAGE_TYPE.get(image_type)
        if not jellyfin_image_type:
            return None
        try:
            # Confirmed pattern for fetching the currently-set image.
            r = requests.get(
                f"{self.url}/items/{item_id}/images/{jellyfin_image_type}/",
                headers=self._headers(), timeout=15,
            )
            return r.content if r.status_code == 200 else None
        except Exception as e:
            logger.debug("[JELLYFIN_CLIENT:%s] download_image failed for %s/%s: %s", self.server_id, item_id, image_type.value, e)
            return None

    def read_image(self, item_id: str, image_type: ImageType) -> Optional[bytes]:
        jellyfin_image_type = _UPLOAD_IMAGE_TYPE.get(image_type)
        if image_type == ImageType.SQUARE_ART or not jellyfin_image_type:
            return None
        r = requests.get(f"{self.url}/items/{item_id}/images/{jellyfin_image_type}/",
                         headers=self._headers(), timeout=15)
        if r.status_code == 200:
            return r.content or None
        if r.status_code == 404:
            return None
        raise RuntimeError(f"the server answered {r.status_code}")

    def remote_image_urls(self, item_id: str) -> List[str]:
        """The pictures the server's own metadata providers have for an item's
        Primary image (an episode's still), best first, those without text
        before those with a language. Raises on a failed request."""
        r = requests.get(f"{self.url}/Items/{item_id}/RemoteImages", headers=self._headers(),
                         params={"type": "Primary", "limit": 20}, timeout=30)
        r.raise_for_status()
        found = [i for i in r.json().get("Images") or [] if str(i.get("Url") or "").startswith(("http://", "https://"))]
        return [i["Url"] for i in sorted(found, key=lambda i: bool(i.get("Language")))]

    def remove_label(self, item_id: str, label: str, content_type: Optional[str] = None) -> bool:
        # Deliberately a no-op -- no Jellyfin/Emby tag-write mechanism is
        # confirmed to exist in practice. Simposter's own dedup doesn't need
        # this either (it's DB-based). See plan doc sec10's explicit
        # "skip write-back" call.
        logger.debug("[JELLYFIN_CLIENT:%s] remove_label is a no-op for Jellyfin/Emby (no confirmed write mechanism) -- see plan doc sec10", self.server_id)
        return False

    def add_label(self, item_id: str, label: str) -> bool:
        logger.debug("[JELLYFIN_CLIENT:%s] add_label is a no-op for Jellyfin/Emby (no confirmed write mechanism) -- see plan doc sec10", self.server_id)
        return False

    def find_item_by_external_id(self, tmdb_id: Optional[Any], tvdb_id: Optional[Any],
                                  media_type: str, library_id: Optional[str] = None,
                                  imdb_id: Optional[str] = None, title: Optional[str] = None,
                                  year: Optional[Any] = None) -> Optional[str]:
        # Deliberately does NOT use title+year+path matching (a known-fragile
        # approach, per plan doc sec10) or a guessed server-side ProviderIds
        # filter parameter (unconfirmed against Jellyfin's real API). Instead
        # reuses the confirmed bulk /Items
        # endpoint and filters client-side on an exact ProviderIds match --
        # slower for a very large library than a real server-side filter would
        # be, but correct without relying on unverified API surface. Revisit
        # with a server-side filter once Jellyfin's own OpenAPI spec is
        # checked (plan doc sec13's closing recommendation).
        # A show is matched by TVDB id, else TMDb id: Plex stops using TheTVDB
        # on Dec 3, 2026, so a Plex copy's cached show may only have a TMDb id.
        # v2.1.23: then by IMDb id, then by name and year (below), so a title
        # its server knows by other ids still matches; Jellyfin 10.9+ has no
        # TheTVDB without its plugin, so a new show often has no Tvdb id.
        if media_type == "movie" and (tmdb_id or imdb_id or title):
            item_type = "Movie"
            checks = [(k, str(v)) for k, v in (("Tmdb", tmdb_id), ("Imdb", imdb_id)) if v]
        elif media_type == "tv" and (tvdb_id or tmdb_id or imdb_id or title):
            item_type = "Series"
            checks = [(k, str(v)) for k, v in (("Tvdb", tvdb_id), ("Tmdb", tmdb_id), ("Imdb", imdb_id)) if v]
        else:
            return None

        try:
            params = {
                "Recursive": "true",
                "IncludeItemTypes": item_type,
                "Fields": "ProviderIds,OriginalTitle",
                # Without this, a library with "group movies into collections"
                # returns a movie that's in a BoxSet (Rocky, Moana...) only as
                # the BoxSet, so the lookup never finds it (Quirk #230).
                "CollapseBoxSetItems": "false",
            }
            if library_id:
                # Real bug fix, not defensive: without this, a tmdb_id present
                # in more than one library on the same server (a duplicate/4K
                # copy, or an untracked library sharing the server) resolves
                # nondeterministically to whichever match Jellyfin lists
                # first -- see this method's docstring in base.py.
                params["ParentId"] = library_id
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=30)
            r.raise_for_status()
            items = r.json().get("Items", [])
            for target_key, target_val in checks:
                for item in items:
                    if str(provider_id(item.get("ProviderIds"), target_key) or "").lower() == target_val.lower():
                        return item.get("Id")
            return self._match_by_name(items, title, year, checks)
        except Exception as e:
            logger.error("[JELLYFIN_CLIENT:%s] find_item_by_external_id failed (tmdb=%s tvdb=%s): %s", self.server_id, tmdb_id, tvdb_id, e)
            return None

    def _match_by_name(self, items: List[dict], title: Optional[str], year: Optional[Any],
                       checks: List[tuple]) -> Optional[str]:
        """The one item with this name (and year, one either side) that has
        none of the given ids set to something else (v2.1.23). None when no
        name was given, or when none or several items fit."""
        want = _name_key(title)
        if not want:
            return None
        try:
            y = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            y = None
        fits = []
        for item in items:
            names = {_name_key(item.get("Name")), _name_key(item.get("OriginalTitle"))}
            if want not in names:
                continue
            iy = item.get("ProductionYear")
            if y is not None and iy and abs(int(iy) - y) > 1:
                continue
            ids = item.get("ProviderIds") or {}
            if any((provider_id(ids, k) or "").lower() not in ("", v.lower()) for k, v in checks):
                continue  # another title with the same name
            fits.append(item)
        if len(fits) != 1:
            if len(fits) > 1:
                logger.info("[JELLYFIN_CLIENT:%s] %d items are named %r; not matching by name", self.server_id, len(fits), title)
            return None
        logger.info("[JELLYFIN_CLIENT:%s] Matched %r by name and year (its ids on the server: %s)",
                    self.server_id, title, ", ".join(f"{k} {v}" for k, v in (fits[0].get("ProviderIds") or {}).items()) or "none")
        return fits[0].get("Id")

    def get_folder_name(self, item_id: str, is_tv: bool = False) -> Optional[str]:
        # Confirmed: Path is directly on the item (no need for Plex's
        # first-episode workaround, since Fields=Path is requested straight
        # off the movie/series item itself). NOT independently verified
        # here that a Jellyfin Series-level item's Path is its own show
        # folder rather than empty/an episode path -- worth confirming
        # against a real TV library specifically.
        items = self._fetch_items_by_ids([item_id], fields="Path")
        if not items:
            return None
        path = items[0].get("Path")
        if not path:
            return None
        # A movie's Path is a file; a show's Path is normally already its own
        # folder. Treat anything with a file extension as a file and take its
        # parent; otherwise assume it's already a directory.
        if os.path.splitext(path)[1]:
            return os.path.basename(os.path.dirname(path))
        return os.path.basename(path.rstrip("/\\"))

    def _stream_info(self, item: dict) -> dict:
        """Resolution/codec/audio from an item's MediaStreams (first video and
        first audio stream), in the value names get_item_metadata() uses."""
        info: dict = {}
        for stream in item.get("MediaStreams") or []:
            stream_type = stream.get("Type")
            if stream_type == "Video" and "video_resolution" not in info:
                w = stream.get("Width") or item.get("Width")
                info["video_resolution"] = self._classify_resolution(w) if w else None
                info["video_codec"] = (stream.get("Codec") or "").lower() or None
            elif stream_type == "Audio" and "audio_codec" not in info:
                info["audio_codec"] = (stream.get("Codec") or "").lower() or None
                channels = stream.get("Channels")
                info["audio_channels"] = str(channels) if channels else None
                info["audio_language"] = self._normalize_language(stream.get("Language"))
        return {k: v for k, v in info.items() if v}

    def list_episode_media(self, series_item_id: str) -> List[tuple]:
        """[(season_id, info)] for every episode of a series, for show/season
        quality on overlays (a series or season has no streams of its own)."""
        try:
            params = {
                "ParentId": series_item_id,
                "IncludeItemTypes": "Episode",
                "Recursive": "true",
                "Fields": "MediaStreams",
            }
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=30)
            r.raise_for_status()
            return [(item.get("SeasonId"), self._stream_info(item)) for item in r.json().get("Items", [])]
        except Exception as e:
            logger.debug("[JELLYFIN_CLIENT:%s] list_episode_media failed (series=%s): %s", self.server_id, series_item_id, e)
            return []

    def list_episodes(self, series_item_id: str) -> List[dict]:
        """Every episode of a series: [{key, season, episode, title, stamp,
        season_key}] (v1.9.24, title cards; an episode's Primary image is its
        title card). Raises on a failed request."""
        params = {"ParentId": series_item_id, "IncludeItemTypes": "Episode", "Recursive": "true"}
        r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=30)
        r.raise_for_status()
        out = []
        for item in r.json().get("Items", []):
            try:
                # ImageTags.Primary changes when the image does (the change stamp).
                out.append({"key": str(item["Id"]), "season": int(item.get("ParentIndexNumber")),
                            "episode": int(item.get("IndexNumber")), "title": item.get("Name") or "",
                            "stamp": (item.get("ImageTags") or {}).get("Primary") or None,
                            "season_key": str(item["SeasonId"]) if item.get("SeasonId") else None})
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def list_seasons(self, series_item_id: str) -> List[dict]:
        # Same confirmed /Items?ParentId=...&IncludeItemTypes=Season query as
        # find_season_by_index() (Quirk #100), just returning every season
        # instead of filtering to one index. Shape matches exactly what
        # api_tv_show_seasons() already returns for Plex ({key, title, index,
        # thumb}), so the frontend needed zero changes to consume this.
        # `thumb` is deliberately left None -- Jellyfin's own thumb path isn't
        # in the same format the frontend's toPlexPosterUrl() expects, and
        # nothing in this app currently needs a season-list thumbnail for a
        # Jellyfin-sourced show badly enough to build that translation yet.
        try:
            params = {
                "ParentId": series_item_id,
                "IncludeItemTypes": "Season",
                "Recursive": "true",
            }
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=15)
            r.raise_for_status()
            out: List[dict] = []
            for item in r.json().get("Items", []):
                index = item.get("IndexNumber")
                item_id = item.get("Id")
                if index is None or not item_id:
                    continue
                out.append({"key": item_id, "title": item.get("Name") or f"Season {index}", "index": index, "thumb": None})
            out.sort(key=lambda s: s["index"])
            return out
        except Exception as e:
            logger.error("[JELLYFIN_CLIENT:%s] list_seasons failed (series=%s): %s", self.server_id, series_item_id, e)
            return []

    def find_season_by_index(self, series_item_id: str, season_index: int) -> Optional[str]:
        # Confirmed live against a real server (CLAUDE.md Quirk #100) -- the
        # same /Items?ParentId=...&IncludeItemTypes=... shape list_items()
        # already uses, just scoped to a series with IncludeItemTypes=Season.
        # A real response: {Id: '...', Name: 'Season 2', IndexNumber: 2,
        # ProviderIds: {Tvdb: '...'}} -- IndexNumber is Jellyfin's own season
        # number field, matching Simposter's season_index convention
        # (0 = Specials) directly, no translation needed.
        try:
            params = {
                "ParentId": series_item_id,
                "IncludeItemTypes": "Season",
                "Recursive": "true",
            }
            r = requests.get(f"{self.url}/Items", headers=self._headers(), params=params, timeout=15)
            r.raise_for_status()
            for item in r.json().get("Items", []):
                if item.get("IndexNumber") == season_index:
                    return item.get("Id")
            return None
        except Exception as e:
            logger.error("[JELLYFIN_CLIENT:%s] find_season_by_index failed (series=%s season=%s): %s",
                         self.server_id, series_item_id, season_index, e)
            return None


def _record_art_sent(server_id, item_id, image_type, image_bytes) -> None:
    """Logos/backdrops: remember what was sent for drift detection
    (poster_drift.py; posters are recorded by their own send paths)."""
    if image_type == ImageType.THUMB_ART:
        # v1.9.137: Simposter's own thumb art is left alone by the overlays
        # drawn on the server's thumb art (thumb_overlays.py).
        try:
            from ..thumb_overlays import on_sent
            on_sent(server_id, str(item_id), image_bytes)
        except Exception:
            pass
        return
    asset = {ImageType.LOGO: "logo", ImageType.BACKDROP: "backdrop"}.get(image_type)
    if not asset:
        return
    try:
        from ..poster_drift import record_sent
        record_sent(server_id, item_id, image_bytes, asset)
    except Exception:
        pass
