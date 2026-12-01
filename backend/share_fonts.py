"""Fonts for shared files (preset Share and overlay Share).

Which fonts a set of overlay layers uses, which of those must go in a shared
.zip (the ones in config/fonts that another install can't download by itself),
and saving a font from a shared .zip without ever overwriting one already there.
"""
from pathlib import Path
from typing import Iterable, List, Set

from .config import settings

FONT_EXTS = (".ttf", ".otf", ".ttc")


def _fonts_dir() -> Path:
    return Path(settings.CONFIG_DIR) / "fonts"


def font_names_in_elements(elements: Iterable) -> Set[str]:
    """Font names (file stems) overlay layers use via font_family / font_path."""
    names: Set[str] = set()
    for el in elements or []:
        if not isinstance(el, dict):
            continue
        for k in ("font_family", "font_path"):
            v = el.get(k)
            if isinstance(v, str) and v.strip():
                names.add(Path(v.strip().replace("\\", "/")).stem)
    return names


def shareable_font_files(names: Set[str]) -> List[Path]:
    """Font files in config/fonts for these names, skipping fonts the other
    install can download itself (Simposter's font set, Kometa's fonts)."""
    from .templates.universal import _asset_font_entry, _KOMETA_REMOTE_FONTS, _KOMETA_REPO_FONTS, _normalize_font_token
    folder = _fonts_dir()
    if not folder.is_dir():
        return []
    by_stem = {f.stem.lower(): f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in FONT_EXTS}
    out = []
    for name in sorted(names):
        path = by_stem.get(name.lower())
        if not path:
            continue
        token = _normalize_font_token(name)
        try:
            downloadable = bool(_asset_font_entry(name)) or token in _KOMETA_REMOTE_FONTS or token in _KOMETA_REPO_FONTS
        except Exception:
            downloadable = False
        if not downloadable:
            out.append(path)
    return out


def save_font_file(file_name: str, data: bytes) -> bool:
    """Save a font from a shared file into config/fonts. Only the base name is
    used and only font extensions are accepted; an existing font of that name
    is kept. Returns True when the file was written."""
    name = Path(str(file_name or "").replace("\\", "/")).name
    if not name or Path(name).suffix.lower() not in FONT_EXTS or not data:
        return False
    folder = _fonts_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.exists():
        return False
    target.write_bytes(data)
    return True
